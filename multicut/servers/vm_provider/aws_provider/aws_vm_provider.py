"""
AWS VM Provider - Handles Windows VM lifecycle management in AWS
"""

import logging
import os
from typing import Dict, Optional

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from multicut.servers.vm_provider.aws_provider.constants import (
    DEFAULT_AMI_ID,
    DEFAULT_INSTANCE_TYPE,
    DEFAULT_KEY_NAME,
    DEFAULT_REGION,
    ENVIRONMENT_TAG,
    NAME_TAG_KEY,
    VM_ID_TAG_KEY,
    generate_user_data,
)
from multicut.servers.vm_provider.data_models import (
    InstanceInfo,
    InstanceListResponse,
    InstanceStatusResponse,
    VMInstanceResponse,
)

logger = logging.getLogger(__name__)


aws_vm_provider = None


def get_aws_vm_provider() -> "AWSVMProvider":
    global aws_vm_provider
    if aws_vm_provider is None:
        try:
            aws_vm_provider = AWSVMProvider()
        except Exception as e:
            logger.error(f"Failed to initialize AWS VM provider: {e}")
    return aws_vm_provider


def reset_aws_vm_provider():
    global aws_vm_provider
    aws_vm_provider = None


class AWSVMProvider:
    """AWS provider for Windows VM management"""

    def __init__(
        self,
        region: str = DEFAULT_REGION,
        aws_access_key_id: Optional[str] = None,
        aws_secret_access_key: Optional[str] = None,
    ):
        """
        Initialize AWS provider with region and optional credentials

        Args:
            region: AWS region
            aws_access_key_id: Optional access key (if not provided, will use environment variables or IAM role)
            aws_secret_access_key: Optional secret key (if not provided, will use environment variables or IAM role)
        """
        self.region = region

        try:
            if aws_access_key_id and aws_secret_access_key:
                # Use explicit credentials
                self.ec2_client = boto3.client(
                    "ec2",
                    region_name=region,
                    aws_access_key_id=aws_access_key_id,
                    aws_secret_access_key=aws_secret_access_key,
                )
                logger.info(f"Using explicit AWS credentials for region {region}")
            else:
                # Use default credential chain (env vars, IAM role, credentials file)
                self.ec2_client = boto3.client("ec2", region_name=region)

                # Log which credential method is being used
                if os.getenv("AWS_ACCESS_KEY_ID"):
                    logger.info(
                        f"Using AWS credentials from environment variables for region {region}"
                    )
                else:
                    logger.info(
                        f"Using AWS default credential chain (IAM role or credentials file) for region {region}"
                    )
        except Exception as e:
            logger.error(f"Failed to initialize AWS EC2 Client: {e}")
            raise Exception(f"Failed to initialize AWS EC2 Client: {e}")

        # Test credentials by making a simple API call
        try:
            self.ec2_client.describe_regions()
            logger.info("AWS credentials validated successfully")
        except Exception as e:
            logger.error(f"AWS credential validation failed: {str(e)}")
            raise Exception(f"Invalid AWS credentials: {str(e)}")

    def list_instances(
        self, key_name_filter: Optional[str] = None
    ) -> InstanceListResponse:
        """
        List all EC2 instances, optionally filtered by VM ID or key name

        Args:
            key_name_filter: Optional key name to filter instances by key pair

        Returns:
            InstanceListResponse containing list of instances with their details
        """
        try:
            # Build filters for the describe_instances call
            filters = []

            # If filtering by key name, add key name filter
            if key_name_filter:
                filters.append({"Name": "key-name", "Values": [key_name_filter]})

            logger.info(f"Listing EC2 instances with filters: {filters}")

            response = self.ec2_client.describe_instances(Filters=filters)

            instances = []
            for reservation in response["Reservations"]:
                for instance in reservation["Instances"]:
                    # Extract tags
                    tags = {}
                    for tag in instance.get("Tags", []):
                        tags[tag["Key"]] = tag["Value"]

                    # Get VM ID from tags
                    vm_id = tags.get("VM_ID")

                    # Create InstanceInfo object
                    instance_info = InstanceInfo(
                        instance_id=instance["InstanceId"],
                        state=instance["State"]["Name"],
                        instance_type=instance["InstanceType"],
                        ami_id=instance["ImageId"],
                        public_ip=instance.get("PublicIpAddress"),
                        private_ip=instance.get("PrivateIpAddress"),
                        launch_time=instance["LaunchTime"].isoformat(),
                        key_name=instance.get("KeyName"),
                        vm_id=vm_id,
                        tags=tags,
                    )

                    instances.append(instance_info)

            logger.info(f"Found {len(instances)} instances")

            return InstanceListResponse(
                total=len(instances),
                instances=instances,
                region=self.region,
            )

        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            error_message = e.response["Error"]["Message"]
            logger.error(
                f"AWS ClientError listing instances: {error_code} - {error_message}"
            )
            raise Exception(f"AWS error listing instances: {error_message}")

        except Exception as e:
            logger.error(f"Error listing instances: {str(e)}")
            raise Exception(f"Failed to list instances: {str(e)}")

    def create_windows_vm(
        self,
        vm_id: str,
        ami_id: str = DEFAULT_AMI_ID,
        instance_type: str = DEFAULT_INSTANCE_TYPE,
        user_data: Optional[str] = None,
        security_group_ids: Optional[list] = None,
        subnet_id: Optional[str] = None,
        key_name: Optional[str] = DEFAULT_KEY_NAME,
        tags: Optional[Dict[str, str]] = None,
    ) -> VMInstanceResponse:
        """
        Create a Windows VM in AWS

        Args:
            vm_id: Unique identifier for the VM
            ami_id: AWS AMI ID for Windows
            instance_type: EC2 instance type
            user_data: User data script (base64 encoded). If None, will generate default script.
            security_group_ids: List of security group IDs
            subnet_id: Subnet ID for the instance
            key_name: Key pair name for SSH access
            tags: Additional tags for the instance

        Returns:
            VMInstanceResponse containing instance information
        """
        try:
            # Prepare tags
            instance_tags = [
                {"Key": NAME_TAG_KEY, "Value": vm_id},
                {"Key": VM_ID_TAG_KEY, "Value": vm_id},
                {"Key": "Environment", "Value": ENVIRONMENT_TAG},
            ]
            if tags:
                for key, value in tags.items():
                    instance_tags.append({"Key": key, "Value": value})

            # Prepare launch parameters
            launch_params = {
                "ImageId": ami_id,
                "MinCount": 1,
                "MaxCount": 1,
                "InstanceType": instance_type,
                "TagSpecifications": [
                    {"ResourceType": "instance", "Tags": instance_tags}
                ],
            }

            # Add optional parameters
            if user_data:
                launch_params["UserData"] = user_data
            else:
                # Generate default user data if none provided
                launch_params["UserData"] = generate_user_data(vm_id)

            if security_group_ids:
                launch_params["SecurityGroupIds"] = security_group_ids

            if subnet_id:
                launch_params["SubnetId"] = subnet_id

            if key_name:
                launch_params["KeyName"] = key_name

            logger.info(f"Launching Windows VM {vm_id} with AMI {ami_id}")

            # Launch the instance
            response = self.ec2_client.run_instances(**launch_params)

            if not response["Instances"]:
                raise Exception("No instances returned from AWS")

            instance = response["Instances"][0]
            instance_id = instance["InstanceId"]

            logger.info(
                f"Successfully launched VM {vm_id} with instance ID {instance_id}"
            )

            return VMInstanceResponse(
                vm_id=vm_id,
                instance_id=instance_id,
                state=instance["State"]["Name"],
                public_ip=instance.get("PublicIpAddress"),
                private_ip=instance.get("PrivateIpAddress"),
                launch_time=instance["LaunchTime"].isoformat(),
                ami_id=ami_id,
                instance_type=instance_type,
                region=self.region,
            )

        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            error_message = e.response["Error"]["Message"]
            logger.error(
                f"AWS ClientError creating VM {vm_id}: {error_code} - {error_message}"
            )
            raise Exception(f"AWS error creating VM: {error_message}")

        except BotoCoreError as e:
            logger.error(f"AWS BotoCoreError creating VM {vm_id}: {str(e)}")
            raise Exception(f"AWS connection error: {str(e)}")

        except Exception as e:
            logger.error(f"Unexpected error creating VM {vm_id}: {str(e)}")
            raise Exception(f"Failed to create VM: {str(e)}")

    def get_instance_status(self, instance_id: str) -> InstanceStatusResponse:
        """Get the current status of an EC2 instance"""
        try:
            response = self.ec2_client.describe_instances(InstanceIds=[instance_id])

            if (
                not response["Reservations"]
                or not response["Reservations"][0]["Instances"]
            ):
                raise Exception(f"Instance {instance_id} not found")

            instance = response["Reservations"][0]["Instances"][0]

            return InstanceStatusResponse(
                instance_id=instance_id,
                state=instance["State"]["Name"],
                public_ip=instance.get("PublicIpAddress"),
                private_ip=instance.get("PrivateIpAddress"),
                launch_time=instance["LaunchTime"].isoformat(),
                ami_id=instance["ImageId"],
                instance_type=instance["InstanceType"],
            )

        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            error_message = e.response["Error"]["Message"]
            logger.error(
                f"AWS ClientError getting status for {instance_id}: {error_code} - {error_message}"
            )
            raise Exception(f"AWS error getting instance status: {error_message}")

        except Exception as e:
            logger.error(f"Error getting status for instance {instance_id}: {str(e)}")
            raise Exception(f"Failed to get instance status: {str(e)}")

    def terminate_instance(self, instance_id: str) -> bool:
        """Terminate an EC2 instance"""
        try:
            response = self.ec2_client.terminate_instances(InstanceIds=[instance_id])

            if response["TerminatingInstances"]:
                logger.info(
                    f"Successfully initiated termination of instance {instance_id}"
                )
                return True
            else:
                logger.warning(f"No instances found to terminate for {instance_id}")
                return False

        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            error_message = e.response["Error"]["Message"]
            logger.error(
                f"AWS ClientError terminating {instance_id}: {error_code} - {error_message}"
            )
            raise Exception(f"AWS error terminating instance: {error_message}")

        except Exception as e:
            logger.error(f"Error terminating instance {instance_id}: {str(e)}")
            raise Exception(f"Failed to terminate instance: {str(e)}")

    def stop_instance(self, instance_id: str) -> bool:
        """Stop an EC2 instance"""
        try:
            response = self.ec2_client.stop_instances(InstanceIds=[instance_id])

            if response["StoppingInstances"]:
                logger.info(f"Successfully initiated stop of instance {instance_id}")
                return True
            else:
                logger.warning(f"No instances found to stop for {instance_id}")
                return False

        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            error_message = e.response["Error"]["Message"]
            logger.error(
                f"AWS ClientError stopping {instance_id}: {error_code} - {error_message}"
            )
            raise Exception(f"AWS error stopping instance: {error_message}")

        except Exception as e:
            logger.error(f"Error stopping instance {instance_id}: {str(e)}")
            raise Exception(f"Failed to stop instance: {str(e)}")

    def start_instance(self, instance_id: str) -> bool:
        """Start an EC2 instance"""
        try:
            response = self.ec2_client.start_instances(InstanceIds=[instance_id])

            if response["StartingInstances"]:
                logger.info(f"Successfully initiated start of instance {instance_id}")
                return True
            else:
                logger.warning(f"No instances found to start for {instance_id}")
                return False

        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            error_message = e.response["Error"]["Message"]
            logger.error(
                f"AWS ClientError starting {instance_id}: {error_code} - {error_message}"
            )
            raise Exception(f"AWS error starting instance: {error_message}")

        except Exception as e:
            logger.error(f"Error starting instance {instance_id}: {str(e)}")
            raise Exception(f"Failed to start instance: {str(e)}")
