#!/usr/bin/env python3
"""Generate category-level weights from domain-level weights."""

import json
from pathlib import Path

# Domain-level weights from user input
DOMAIN_WEIGHTS = {
    "three_statement_models": 3,
    "cohort_analysis": 3,
    "ar_ap_aging": 3,
    "bank_reconciliation": 1,
    "dcf_model": 1,
    "lbo_model": 1,
    "acquisition_pro_forma_real_estate": 2,
    "customer_vendor_analysis": 1.5,  # Split "Other Data Analysis" (3) between two domains
    "data_dump_to_insight_dashboard": 1.5,
}


def load_domains():
    """Load domains.json from src/task_labeling/."""
    domains_path = Path(__file__).parent.parent.parent / "src" / "task_labeling" / "domains.json"
    with open(domains_path) as f:
        return json.load(f)


def generate_category_weights(domains, domain_weights):
    """Distribute domain weights equally across categories, aggregating by unique category."""
    # First, calculate contribution from each domain to each category
    category_contributions = {}

    for domain, categories in domains.items():
        if domain == "tools":
            # Skip tools domain for now
            continue

        if domain not in domain_weights:
            print(f"Warning: {domain} not in domain_weights, skipping")
            continue

        domain_weight = domain_weights[domain]
        # Distribute equally across all categories in this domain
        category_weight = domain_weight / len(categories)

        for category in categories:
            if category not in category_contributions:
                category_contributions[category] = 0
            category_contributions[category] += category_weight

    # Convert to dict with rounded weights
    category_weights = {
        category: round(weight, 4)
        for category, weight in category_contributions.items()
    }

    return category_weights


def write_json(category_weights, output_path):
    """Write category weights to JSON file."""
    with open(output_path, "w") as f:
        json.dump(category_weights, f, indent=2, sort_keys=True)

    print(f"Wrote {len(category_weights)} unique category weights to {output_path}")


def main():
    domains = load_domains()
    category_weights = generate_category_weights(domains, DOMAIN_WEIGHTS)

    output_path = Path(__file__).parent / "input" / "category_weights.json"
    write_json(category_weights, output_path)

    # Print summary statistics
    total_weight = sum(category_weights.values())
    print(f"\nTotal weight: {total_weight:.2f} (expected: {sum(DOMAIN_WEIGHTS.values())})")
    print("\nTop 10 categories by weight:")
    sorted_categories = sorted(category_weights.items(), key=lambda x: x[1], reverse=True)
    for category, weight in sorted_categories[:10]:
        print(f"  {category}: {weight}")


if __name__ == "__main__":
    main()
