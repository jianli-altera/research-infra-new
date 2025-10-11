## AWS

We need to create a service account that has the proper permissions.

### Required AWS Permissions

Based on the AWS VM provider implementation, the service account needs the following EC2 permissions:

- **EC2 Instance Management**: Create, start, stop, terminate instances
- **Instance Information**: Describe instances, regions, and instance details
- **Tagging**: Create and manage instance tags
- **Filtering**: Query instances by various criteria

### Step-by-Step Instructions

#### Use Existing One

There is a user called `multicut-vm-manager` created for this purpose, and it belongs to `windows-vm-manager`. If you only need the access key, talk to @Feitong Yang or someone, or jump to sub-step (3) in [Create AWS User](#create-aws-user). If you don't see it, you can follow the step 1 to create the new user group and users and get the access key.

#### Create AWS User

##### (1) Create IAM Policy

First, create a custom IAM policy with the required permissions:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "EC2InstanceManagement",
      "Effect": "Allow",
      "Action": [
        "ec2:RunInstances",
        "ec2:TerminateInstances",
        "ec2:StartInstances",
        "ec2:StopInstances",
        "ec2:RebootInstances"
      ],
      "Resource": "*"
    },
    {
      "Sid": "EC2InstanceInformation",
      "Effect": "Allow",
      "Action": [
        "ec2:DescribeInstances",
        "ec2:DescribeRegions",
        "ec2:DescribeInstanceStatus",
        "ec2:DescribeInstanceAttribute",
        "ec2:DescribeImages",
        "ec2:DescribeKeyPairs",
        "ec2:DescribeSecurityGroups",
        "ec2:DescribeSubnets",
        "ec2:DescribeVpcs"
      ],
      "Resource": "*"
    },
    {
      "Sid": "EC2Tagging",
      "Effect": "Allow",
      "Action": ["ec2:CreateTags", "ec2:DeleteTags", "ec2:DescribeTags"],
      "Resource": "*"
    },
    {
      "Sid": "EC2LaunchTemplates",
      "Effect": "Allow",
      "Action": [
        "ec2:DescribeLaunchTemplates",
        "ec2:DescribeLaunchTemplateVersions"
      ],
      "Resource": "*"
    }
  ]
}
```

##### (2) Create IAM User

1. **Navigate to AWS Console**:

   - Go to [AWS IAM Console](https://console.aws.amazon.com/iam/)
   - Sign in with your AWS account

2. **Create User Group** (skip if existed):

   - Click "User groups" in the left sidebar
   - Click "Create group"
   - Enter group name: `windows-vm-manager`
   - Click "Create group"

3. **Attach Inline Policy to the Group**:

   - Select the `windows-vm-manager` group you just created
   - Go to the "Permissions" tab
   - Click "Add permissions" → "Create inline policy"
   - Click "JSON" tab
   - Copy and paste the policy JSON from step 1 above
   - Click "Next: Tags" (optional)
   - Click "Next: Review"
   - Enter policy name: `WindowsVMManagementPolicy`
   - Click "Create policy"

4. **Create New User**:

   - Click "Users" in the left sidebar
   - Click "Create user"
   - Enter username: `multicut-vm-manager`
   - Select "Add user to group"
   - Select the group: `windows-vm-manager`
   - Click "Next: Tags" (optional)
   - Click "Next: Review"
   - Click "Create user"

##### (3) Generate Access Keys

1. **Access User Details**:

   - Click on the newly created user `multicut-vm-manager`
   - Go to "Security credentials" tab

2. **Create Access Key**:

   - Click "Create access key"
   - Select "Application running outside AWS"
   - Add description: "Modal server access for multicut VM management"
   - Click "Create access key"

3. **Save Credentials**:
   - **IMPORTANT**: Copy and save both:
     - Access Key ID
     - Secret Access Key
   - Download the CSV file as backup
   - Click "Done"

### Configure Modal Server

Add the AWS credentials to your Modal server environment:

0. **Update the Secret in Modal Secret**: [fairies/training2](https://modal.com/secrets/fairies/training2) and find the `aws-vm-manager` secret.

   ```python
   import modal
   aws_secret = modal.Secret.from_name(
     "aws-vm-manager",
     required_keys=["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_DEFAULT_REGION"],
     # Note: we currently use the fairies/training2 environment for the aws credentials
     environment_name="training2",
   )
   ```

1. **Or Configure in Modal**:

   ```python
   import modal

   # Create a Modal secret with AWS credentials
   aws_secret = modal.Secret.from_dict({
       "AWS_ACCESS_KEY_ID": "your-access-key-id",
       "AWS_SECRET_ACCESS_KEY": "your-secret-access-key",
       "AWS_DEFAULT_REGION": "us-west-1"
   })

   ```

#### 3. Test Configuration

Test the setup by running a simple AWS operation.

```python
import modal

aws_secret = modal.Secret.from_name(
  "aws-vm-manager",
  required_keys=["AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_DEFAULT_REGION"],
  # Note: we currently use the fairies/training2 environment for the aws credentials
  environment_name="training2",
)

app = modal.App(
    image=modal.Image.debian_slim(python_version="3.12").pip_install("boto3")
)


@app.function(secrets=[aws_secret])
def test_aws_credentials():
    import boto3

    # Test AWS credentials
    try:
        ec2_client = boto3.client("ec2")
        response = ec2_client.describe_regions()
        print(f"✅ AWS credentials working! Found {len(response['Regions'])} regions")
    except Exception as e:
        print(f"❌ AWS credentials failed: {e}")

```

### Security Best Practices

1. **Principle of Least Privilege**: The policy only grants necessary EC2 permissions
2. **Regular Rotation**: Rotate access keys every 90 days
3. **Monitor Usage**: Enable CloudTrail to monitor API usage
4. **Resource Tagging**: Use consistent tagging for cost tracking and management
