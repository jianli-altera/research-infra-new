from typing import Dict, List, Optional

from monitoring.betterstack.config import BetterStackClient
from monitoring.betterstack.endpoints import get_status_page_config


class StatusPageManager:
    """
    Manager for Better Stack status pages.

    Handles:
    - Creating status pages
    - Adding monitors/heartbeats to status page
    - Organizing resources into sections
    - Password protection
    """

    def __init__(self, client: BetterStackClient):
        """
        Initialize status page manager.

        Args:
            client: Better Stack API client
        """
        self.client = client

    def list_status_pages(self) -> List[Dict]:
        """
        List all existing status pages.

        Returns:
            List of status page dictionaries
        """
        response = self.client._make_request("GET", "/status-pages")

        if self.client.dry_run:
            return []

        return response.get("data", [])

    def find_status_page_by_subdomain(self, subdomain: str) -> Optional[Dict]:
        """
        Find a status page by subdomain.

        Args:
            subdomain: Status page subdomain to search for

        Returns:
            Status page dict if found, None otherwise
        """
        pages = self.list_status_pages()

        for page in pages:
            attrs = page.get("attributes", {})
            if attrs.get("subdomain") == subdomain:
                return page

        return None

    def create_status_page(
        self,
        company_name: str,
        company_url: str,
        subdomain: str,
        password: Optional[str] = None,
        timezone: str = "Pacific Time (US & Canada)",
    ) -> Dict:
        """
        Create a new status page.

        Args:
            company_name: Company name
            company_url: Company website URL
            subdomain: Unique subdomain for status page
            password: Optional password for protection
            timezone: Timezone for status page (Rails timezone format)

        Returns:
            Created status page data
        """
        data = {
            "company_name": company_name,
            "company_url": company_url,
            "subdomain": subdomain,
            "timezone": timezone,
            "design": "v2",  # Use modern design
            "theme": "light",
            "history": 90,  # Show 90 days of history
        }

        if password:
            data["password_enabled"] = True
            data["password"] = password

        print(f"Creating status page: {subdomain}.betteruptime.com")
        response = self.client._make_request("POST", "/status-pages", data=data)

        if not self.client.dry_run:
            page = response.get("data", {})
            page_id = page.get("id")
            subdomain = page.get("attributes", {}).get("subdomain")
            print(f"✓ Created status page: https://{subdomain}.betteruptime.com (ID: {page_id})")
            return page

        return response

    def update_status_page(self, page_id: str, password: Optional[str] = None, **kwargs) -> Dict:
        """
        Update an existing status page.

        Args:
            page_id: Status page ID
            password: Optional password for protection
            **kwargs: Additional fields to update

        Returns:
            Updated status page data
        """
        data = kwargs.copy()

        if password:
            data["password_enabled"] = True
            data["password"] = password

        print(f"Updating status page ID: {page_id}")
        response = self.client._make_request("PATCH", f"/status-pages/{page_id}", data=data)

        if not self.client.dry_run:
            print("✓ Updated status page")
            return response.get("data", {})

        return response

    def create_or_update_status_page(
        self, company_name: str, company_url: str, subdomain: str, password: Optional[str] = None
    ) -> str:
        """
        Idempotent create/update for status pages.

        Args:
            company_name: Company name
            company_url: Company website URL
            subdomain: Unique subdomain
            password: Optional password

        Returns:
            Status page ID
        """
        existing = self.find_status_page_by_subdomain(subdomain)

        if existing:
            page_id = existing.get("id")
            print(f"✓ Status page exists: {subdomain}.betteruptime.com (ID: {page_id})")

            # Update if password changed
            if password:
                self.update_status_page(page_id, password=password)

            return page_id
        else:
            page = self.create_status_page(
                company_name=company_name,
                company_url=company_url,
                subdomain=subdomain,
                password=password,
            )
            return page.get("id") if not self.client.dry_run else "dry_run_page_id"

    def create_section(self, page_id: str, name: str, position: int = 0) -> Dict:
        """
        Create a section on a status page.

        Args:
            page_id: Status page ID
            name: Section name
            position: Section position (0 = top)

        Returns:
            Created section data
        """
        data = {"name": name, "position": position}

        print(f"Creating section: {name}")
        response = self.client._make_request("POST", f"/status-pages/{page_id}/sections", data=data)

        if not self.client.dry_run:
            section = response.get("data", {})
            section_id = section.get("id")
            print(f"✓ Created section: {name} (ID: {section_id})")
            return section

        return response

    def list_sections(self, page_id: str) -> List[Dict]:
        """
        List all sections on a status page.

        Args:
            page_id: Status page ID

        Returns:
            List of section dictionaries
        """
        response = self.client._make_request("GET", f"/status-pages/{page_id}/sections")

        if self.client.dry_run:
            return []

        return response.get("data", [])

    def find_section_by_name(self, page_id: str, name: str) -> Optional[Dict]:
        """
        Find a section by name.

        Args:
            page_id: Status page ID
            name: Section name to search for

        Returns:
            Section dict if found, None otherwise
        """
        sections = self.list_sections(page_id)

        for section in sections:
            attrs = section.get("attributes", {})
            if attrs.get("name") == name:
                return section

        return None

    def add_resource(
        self,
        page_id: str,
        resource_id: str,
        resource_type: str,
        public_name: str,
        section_id: Optional[str] = None,
        explanation: Optional[str] = None,
    ) -> Dict:
        """
        Add a monitor or heartbeat to the status page.

        Args:
            page_id: Status page ID
            resource_id: Monitor or heartbeat ID
            resource_type: "Monitor" or "Heartbeat"
            public_name: Display name on status page
            section_id: Optional section to place resource in
            explanation: Optional description text

        Returns:
            Created resource data
        """
        data = {
            "resource_id": resource_id,
            "resource_type": resource_type,
            "public_name": public_name,
            "widget_type": "history",  # Show uptime history
        }

        if section_id:
            data["status_page_section_id"] = section_id

        if explanation:
            data["explanation"] = explanation

        print(f"Adding resource: {public_name} ({resource_type})")
        response = self.client._make_request(
            "POST", f"/status-pages/{page_id}/resources", data=data
        )

        if not self.client.dry_run:
            resource = response.get("data", {})
            print(f"✓ Added resource: {public_name}")
            return resource

        return response

    def update_resource(
        self,
        page_id: str,
        status_page_resource_id: str,
        public_name: Optional[str] = None,
        section_id: Optional[str] = None,
        explanation: Optional[str] = None,
    ) -> Dict:
        """
        Update an existing resource on the status page.

        Args:
            page_id: Status page ID
            status_page_resource_id: The status page resource ID (not the monitor/heartbeat ID)
            public_name: New display name
            section_id: New section to move resource to
            explanation: New description text

        Returns:
            Updated resource data
        """
        data = {}

        if public_name is not None:
            data["public_name"] = public_name

        if section_id is not None:
            data["status_page_section_id"] = section_id

        if explanation is not None:
            data["explanation"] = explanation

        if not data:
            # Nothing to update
            return {}

        print(f"Updating resource: {public_name or status_page_resource_id}")
        response = self.client._make_request(
            "PATCH", f"/status-pages/{page_id}/resources/{status_page_resource_id}", data=data
        )

        if not self.client.dry_run:
            resource = response.get("data", {})
            print("✓ Updated resource")
            return resource

        return response

    def list_resources(self, page_id: str) -> List[Dict]:
        """
        List all resources on a status page.

        Args:
            page_id: Status page ID

        Returns:
            List of resource dictionaries
        """
        response = self.client._make_request("GET", f"/status-pages/{page_id}/resources")

        if self.client.dry_run:
            return []

        return response.get("data", [])

    def find_resource(
        self, page_id: str, resource_id: str, resource_type: str, debug: bool = False
    ) -> Optional[Dict]:
        """
        Find a resource on a status page by resource ID and type.

        Args:
            page_id: Status page ID
            resource_id: Monitor or heartbeat ID
            resource_type: "Monitor" or "Heartbeat"
            debug: Print debug information

        Returns:
            Resource dict if found, None otherwise
        """
        resources = self.list_resources(page_id)

        if debug:
            rid_type = type(resource_id).__name__
            print(f"    Searching for: resource_id={resource_id} (type={rid_type})")
            print(f"    resource_type={resource_type}")
            print(f"    Found {len(resources)} total resources on page")

        for resource in resources:
            attrs = resource.get("attributes", {})
            existing_resource_id = attrs.get("resource_id")
            existing_resource_type = attrs.get("resource_type")

            if debug:
                eid_type = type(existing_resource_id).__name__
                print(
                    f"      Comparing with: resource_id={existing_resource_id} "
                    f"(type={eid_type}), resource_type={existing_resource_type}"
                )

            # Compare both as strings and as raw values (handle int/str differences)
            resource_id_match = False
            if str(existing_resource_id) == str(resource_id):
                resource_id_match = True
            elif existing_resource_id == resource_id:
                resource_id_match = True
            else:
                # Try int comparison if resource_id is a numeric string
                try:
                    if isinstance(resource_id, str) and resource_id.isdigit():
                        if int(resource_id) == existing_resource_id:
                            resource_id_match = True
                except (ValueError, TypeError):
                    pass

            if resource_id_match and existing_resource_type == resource_type:
                if debug:
                    print("      ✓ Match found!")
                return resource

        if debug:
            print("      ✗ No match found")
        return None


def setup_status_page(
    client: BetterStackClient, monitor_ids: Dict[str, str], heartbeat_ids: Dict[str, str]
) -> str:
    """
    Set up complete status page with monitors and sections.

    Args:
        client: Better Stack API client
        monitor_ids: Mapping of config IDs to Better Stack monitor IDs
        heartbeat_ids: Mapping of config IDs to Better Stack heartbeat IDs

    Returns:
        Status page ID
    """
    manager = StatusPageManager(client)

    # Load configuration
    config = get_status_page_config()

    if not config.get("enabled", False):
        print("Status page is disabled in configuration")
        return ""

    # Status page settings
    subdomain = config.get("default_url_prefix", "frl-research-infra")
    company_name = "FRL / Research Infra"
    company_url = "https://fundamentalresearchlabs.ai/"

    # Password protection
    password = None
    # TODO: add password protection later
    # if config.get("password_protected", False):
    #     password = "research2024"  # TODO: Load from secrets
    #     print("⚠️  Status page will be password protected")

    # Create or update status page
    print("=" * 60)
    print("CONFIGURING STATUS PAGE")
    print("=" * 60)

    page_id = manager.create_or_update_status_page(
        company_name=company_name, company_url=company_url, subdomain=subdomain, password=password
    )

    if client.dry_run:
        print("\n✓ Status page would be configured (dry run)")
        return page_id

    # Create sections
    print("\nCreating sections...")
    sections = {}

    for group in config.get("monitor_groups", []):
        section_name = group["name"]
        section = manager.find_section_by_name(page_id, section_name)

        if not section:
            section = manager.create_section(page_id, section_name)

        sections[section_name] = section.get("id")

    # Add monitors to sections
    print("\nAdding monitors to status page...")

    for group in config.get("monitor_groups", []):
        section_name = group["name"]
        section_id = sections.get(section_name)

        for monitor_config_id in group["monitors"]:
            # Check if it's an HTTP monitor or heartbeat
            if monitor_config_id in monitor_ids:
                resource_id = monitor_ids[monitor_config_id]
                resource_type = "Monitor"
            elif monitor_config_id in heartbeat_ids:
                resource_id = heartbeat_ids[monitor_config_id]
                resource_type = "Heartbeat"
            else:
                print(f"⚠️  Skipping unknown resource: {monitor_config_id}")
                continue

            # Get a friendly name from config ID
            public_name = monitor_config_id.replace("_", " ").title()

            # Check if resource already exists
            print(f"  Checking if {resource_type} {resource_id} already exists...")
            existing_resource = manager.find_resource(
                page_id, resource_id, resource_type, debug=True
            )
            if existing_resource:
                # Update existing resource if needed
                existing_attrs = existing_resource.get("attributes", {})
                status_page_resource_id = existing_resource.get("id")

                needs_update = False
                update_fields = {}

                if existing_attrs.get("public_name") != public_name:
                    update_fields["public_name"] = public_name
                    needs_update = True

                if existing_attrs.get("status_page_section_id") != section_id:
                    update_fields["section_id"] = section_id
                    needs_update = True

                if needs_update:
                    manager.update_resource(
                        page_id=page_id,
                        status_page_resource_id=status_page_resource_id,
                        **update_fields,
                    )
                else:
                    print(f"✓ Resource already up-to-date: {public_name}")
                continue

            manager.add_resource(
                page_id=page_id,
                resource_id=resource_id,
                resource_type=resource_type,
                public_name=public_name,
                section_id=section_id,
            )

    print(f"\n✓ Status page configured: https://{subdomain}.betteruptime.com")

    if password:
        print(f"  Password: {password}")

    return page_id
