"""AWS service layer for longcut benchmark execution.

This module encapsulates all AWS-specific logic (SQS, DynamoDB, IAM) that was
previously embedded in run_longcut_impl. This provides:
- Cleaner separation of concerns
- Easier testing (mock this service)
- Centralized AWS credential management
- Better error handling and logging
"""

import asyncio
import json
import logging
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, Optional

import boto3
from botocore.exceptions import BotoCoreError, ClientError

try:
    from benchmarking.service.longcut_config import LongcutConfig, get_config
    from benchmarking.type.event import LongcutRunDefinition
except ImportError:
    # Fallback for direct script execution
    from service.longcut_config import LongcutConfig, get_config
    from type.event import LongcutRunDefinition

logger = logging.getLogger(__name__)


class JobStatus(str, Enum):
    """Job status values in DynamoDB."""

    QUEUED = "QUEUED"
    DEQUEUED = "DEQUEUED"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    ABANDONED = "ABANDONED"


@dataclass
class AWSCredentials:
    """Temporary AWS credentials from STS."""

    access_key_id: str
    secret_access_key: str
    session_token: str
    expiration: datetime


@dataclass
class JobSubmissionResult:
    """Result from submitting a job to the queue."""

    run_id: str
    message_id: str
    sequence_number: Optional[str] = None


@dataclass
class JobStatusResult:
    """Result from checking job status."""

    run_id: str
    status: JobStatus
    timestamp: datetime
    error_message: Optional[str] = None


class LongcutAWSService:
    """Service for managing AWS resources for longcut benchmarks.

    This class handles:
    - AWS authentication via STS assume role
    - Job submission to SQS FIFO queue
    - Status tracking via DynamoDB
    - Polling for job completion
    """

    def __init__(self, config: Optional[LongcutConfig] = None):
        """Initialize AWS service with configuration.

        Args:
            config: Longcut configuration. If None, uses global config.
        """
        self.config = config or get_config()
        self._credentials: Optional[AWSCredentials] = None
        self._sqs_client = None
        self._ddb_client = None

    async def authenticate(self) -> AWSCredentials:
        """Authenticate with AWS using Modal's identity token.

        Returns:
            AWSCredentials with temporary credentials

        Raises:
            RuntimeError: If MODAL_IDENTITY_TOKEN is not available
            ClientError: If AWS authentication fails
        """
        modal_token = os.getenv("MODAL_IDENTITY_TOKEN")
        if not modal_token:
            raise RuntimeError(
                "MODAL_IDENTITY_TOKEN not found in environment. "
                "This must be set by Modal runtime."
            )

        logger.info(
            "Authenticating with AWS using role %s",
            self.config.iam_role_arn,
        )

        try:
            sts = boto3.client("sts", region_name=self.config.region)
            response = sts.assume_role_with_web_identity(
                RoleArn=self.config.iam_role_arn,
                RoleSessionName="longcut-zweihander-modal-runner",
                WebIdentityToken=modal_token,
            )

            creds = response["Credentials"]
            self._credentials = AWSCredentials(
                access_key_id=creds["AccessKeyId"],
                secret_access_key=creds["SecretAccessKey"],
                session_token=creds["SessionToken"],
                expiration=creds["Expiration"],
            )

            logger.info("Successfully authenticated with AWS")
            return self._credentials

        except ClientError as e:
            logger.error("AWS authentication failed: %s", e)
            raise

    async def submit_job(
        self, run_definition: LongcutRunDefinition
    ) -> JobSubmissionResult:
        """Submit a job to SQS and create DynamoDB tracking entry.

        Args:
            run_definition: Complete run definition with turns, files, etc.

        Returns:
            JobSubmissionResult with run_id and message_id

        Raises:
            ClientError: If SQS or DynamoDB operation fails
        """
        logger.info(
            "Submitting job to SQS - benchmark_id=%s, task_id=%s, run_id=%s",
            run_definition.benchmark_id,
            run_definition.task_id,
            run_definition.run_id,
        )

        # Prepare SQS message body
        message_body = {
            "files": run_definition.turns[0].files,
            "prompts": [turn.user for turn in run_definition.turns],
        }

        # Prepare message attributes
        message_attributes = {
            "initial_sheet": {
                "DataType": "String",
                "StringValue": run_definition.initial_sheet,
            },
            "be_id": {
                "DataType": "String",
                "StringValue": run_definition.benchmark_id,
            },
            "task_id": {
                "DataType": "String",
                "StringValue": run_definition.task_id,
            },
            "api_url": {
                "DataType": "String",
                "StringValue": run_definition.api_url,
            },
        }

        try:
            # Send message to SQS FIFO queue
            sqs = self._get_sqs_client()
            sqs_response = sqs.send_message(
                QueueUrl=self.config.sqs_queue_url,
                MessageGroupId=run_definition.run_id,
                MessageDeduplicationId=run_definition.run_id,
                MessageBody=json.dumps(message_body),
                MessageAttributes=message_attributes,
            )

            logger.debug(
                "SQS message sent - message_id=%s",
                sqs_response.get("MessageId"),
            )

            # Create initial DynamoDB entry with QUEUED status
            ddb = self._get_ddb_client()
            ddb.put_item(
                TableName=self.config.dynamodb_table,
                Item={
                    "run": {"S": run_definition.run_id},
                    "status": {"S": JobStatus.QUEUED.value},
                },
            )

            logger.info(
                "Job submitted successfully - run_id=%s, status=QUEUED",
                run_definition.run_id,
            )

            return JobSubmissionResult(
                run_id=run_definition.run_id,
                message_id=sqs_response.get("MessageId"),
                sequence_number=sqs_response.get("SequenceNumber"),
            )

        except (ClientError, BotoCoreError) as e:
            logger.error(
                "Failed to submit job - run_id=%s, error=%s",
                run_definition.run_id,
                e,
            )
            raise

    async def get_job_status(self, run_id: str) -> JobStatusResult:
        """Get current job status from DynamoDB.

        Args:
            run_id: Unique run identifier

        Returns:
            JobStatusResult with current status

        Raises:
            ClientError: If DynamoDB operation fails
            KeyError: If run_id not found
        """
        try:
            ddb = self._get_ddb_client()
            response = ddb.get_item(
                TableName=self.config.dynamodb_table,
                Key={"run": {"S": run_id}},
            )

            item = response.get("Item")
            if not item:
                raise KeyError(f"Run {run_id} not found in DynamoDB")

            status_str = item.get("status", {}).get("S")
            status = JobStatus(status_str) if status_str else JobStatus.QUEUED

            return JobStatusResult(
                run_id=run_id,
                status=status,
                timestamp=datetime.now(timezone.utc),
            )

        except (ClientError, BotoCoreError) as e:
            logger.error("Failed to get job status - run_id=%s, error=%s", run_id, e)
            raise

    async def wait_for_completion(
        self,
        run_id: str,
        start_time: datetime,
    ) -> JobStatusResult:
        """Poll job status until completion or failure.

        This replaces the blocking while loop in run_longcut_impl with
        structured status checking and better logging.

        Args:
            run_id: Unique run identifier
            start_time: When the job was submitted (for elapsed time calculation)

        Returns:
            Final JobStatusResult (SUCCESS, FAILED, or ABANDONED)

        Raises:
            ClientError: If DynamoDB polling fails
            TimeoutError: If max timeout exceeded (handled by Modal function timeout)
        """
        logger.info(
            "Starting status polling - run_id=%s, interval=%ds",
            run_id,
            self.config.poll_interval_seconds,
        )

        last_status = None
        running_logged = False

        while True:
            try:
                status_result = await self.get_job_status(run_id)

                # Log status changes
                if status_result.status != last_status:
                    elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
                    logger.info(
                        "Status changed - run_id=%s, status=%s, elapsed=%.1fs",
                        run_id,
                        status_result.status.value,
                        elapsed,
                    )
                    last_status = status_result.status

                # Handle terminal states
                if status_result.status == JobStatus.SUCCESS:
                    elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
                    logger.info(
                        "Job completed successfully - run_id=%s, elapsed=%.1fs",
                        run_id,
                        elapsed,
                    )
                    return status_result

                elif status_result.status in (JobStatus.FAILED, JobStatus.ABANDONED):
                    elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
                    logger.error(
                        "Job failed - run_id=%s, status=%s, elapsed=%.1fs",
                        run_id,
                        status_result.status.value,
                        elapsed,
                    )
                    return status_result

                # Log progress states
                elif status_result.status == JobStatus.QUEUED:
                    elapsed = (datetime.now(timezone.utc) - start_time).total_seconds()
                    logger.info(
                        "Job waiting for worker - run_id=%s, wait_time=%.1fs",
                        run_id,
                        elapsed,
                    )

                elif (
                    status_result.status
                    in (
                        JobStatus.RUNNING,
                        JobStatus.DEQUEUED,
                    )
                    and not running_logged
                ):
                    logger.info(
                        "Job picked up by worker - run_id=%s, status=%s",
                        run_id,
                        status_result.status.value,
                    )
                    running_logged = True

                # Wait before next poll
                await asyncio.sleep(self.config.poll_interval_seconds)

            except Exception as e:
                logger.error(
                    "Error polling job status - run_id=%s, last_status=%s, error=%s",
                    run_id,
                    last_status,
                    e,
                )
                # Re-raise to let caller handle
                raise

    # Private helper methods

    def _get_boto3_creds(self) -> Dict[str, str]:
        """Get credentials in boto3 client format.

        Returns:
            Dict with aws_access_key_id, aws_secret_access_key, aws_session_token

        Raises:
            RuntimeError: If not authenticated
        """
        if not self._credentials:
            raise RuntimeError("Not authenticated. Call authenticate() first.")

        return {
            "aws_access_key_id": self._credentials.access_key_id,
            "aws_secret_access_key": self._credentials.secret_access_key,
            "aws_session_token": self._credentials.session_token,
        }

    def _get_sqs_client(self):
        """Get or create SQS client with current credentials."""
        if not self._sqs_client or not self._credentials:
            self._sqs_client = boto3.client(
                "sqs",
                region_name=self.config.region,
                **self._get_boto3_creds(),
            )
        return self._sqs_client

    def _get_ddb_client(self):
        """Get or create DynamoDB client with current credentials."""
        if not self._ddb_client or not self._credentials:
            self._ddb_client = boto3.client(
                "dynamodb",
                region_name=self.config.region,
                **self._get_boto3_creds(),
            )
        return self._ddb_client
