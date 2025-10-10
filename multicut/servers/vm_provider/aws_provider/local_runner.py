import json
import sys
from typing import Optional

from multicut.servers.vm_provider.aws_provider.aws_vm_provider import AWSVMProvider


def list_instances(
    region: str = "us-west-1",
    *,
    vm_id_filter: Optional[str] = None,
    key_name_filter: Optional[str] = None,
    json_output: bool = False,
):
    """List EC2 instances"""
    try:
        provider = AWSVMProvider(region=region)
        instances_info = provider.list_instances(
            vm_id_filter=vm_id_filter, key_name_filter=key_name_filter
        )

        if json_output:
            print(json.dumps(instances_info, indent=2))
        else:
            print(
                f"🔍 Found {instances_info['total']} instances in region {instances_info['region']}"
            )
            print()

            if instances_info["total"] == 0:
                print("No instances found.")
                return

            # Print table header
            print(
                f"{'VM ID':<20} {'Instance ID':<20} {'State':<12} {'Type':<12} {'Key Name':<20} {'Public IP':<15} {'Launch Time':<20}"
            )
            print("-" * 120)

            # Print each instance
            for instance in instances_info["instances"]:
                vm_id = instance["vm_id"]
                instance_id = instance["instance_id"]
                state = instance["state"]
                instance_type = instance["instance_type"]
                key_name = instance["key_name"] or "N/A"
                public_ip = instance["public_ip"] or "N/A"
                launch_time = instance["launch_time"][:19]  # Remove microseconds

                print(
                    f"{vm_id:<20} {instance_id:<20} {state:<12} {instance_type:<12} {key_name:<20} {public_ip:<15} {launch_time:<20}"
                )

    except Exception as e:
        print(f"❌ Error listing instances: {e}")
        sys.exit(1)


def get_instance_status(instance_id: str, region: str = "us-west-1"):
    """Get detailed status of a specific instance"""
    try:
        provider = AWSVMProvider(region=region)
        status = provider.get_instance_status(instance_id)

        print(f"📊 Instance Status: {instance_id}")
        print(f"   State: {status['state']}")
        print(f"   Type: {status['instance_type']}")
        print(f"   AMI: {status['ami_id']}")
        print(f"   Public IP: {status['public_ip'] or 'N/A'}")
        print(f"   Private IP: {status['private_ip'] or 'N/A'}")
        print(f"   Launch Time: {status['launch_time']}")

    except Exception as e:
        print(f"❌ Error getting instance status: {e}")
        sys.exit(1)


if __name__ == "__main__":
    # list_instances(key_name_filter="longcut-zweihander-ec2-demo-key")
    get_instance_status("i-0b11929fa08a3f5c1")
