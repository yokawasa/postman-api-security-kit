"""One-command, in-memory authorization examples. No API or Postman execution."""
import argparse
from dataclasses import dataclass
import sys


class OrderBook:
    """Synthetic read model. Each optional omission demonstrates one missing control."""

    def __init__(self, omit=None):
        self.omit = omit

    def child(self, parent):
        # This line belongs only to the first of two accessible orders.
        if self.omit != "parent" and parent != "first":
            return None
        return "line-1"

    def receipt(self, reader):
        if self.omit != "owner" and reader != "owner":
            return None
        return "receipt-1"

    def detail(self, role):
        record = {"id": "first", "internal_note": "synthetic"}
        if self.omit != "field" and role != "staff":
            del record["internal_note"]
        return record

    def audit_summary(self, role):
        if self.omit != "role" and role != "auditor":
            return None
        return {"count": 2}

    def visible_orders(self, tenant):
        orders = (("first", "A"), ("second", "B"), ("third", "A"))
        # A single misclassified record leaves the tenant B baseline intact.
        return [key for key, org in orders
                if org == tenant or (self.omit == "tenant" and key == "second")]

    def published_receipt(self, state):
        if self.omit != "approval" and state != "approved":
            return None
        return "published"


@dataclass(frozen=True)
class Example:
    control: str
    description: str
    method: str
    baseline: tuple
    restricted: tuple  # input, expected result, result without the control

    def observe(self, book):
        read = getattr(book, self.method)
        return read(self.baseline[0]), read(self.restricted[0])


EXAMPLES = (
    Example("parent", "BOLA: check the child belongs to the parent", "child",
            ("first", "line-1"), ("second", None, "line-1")),
    Example("owner", "BOLA: restrict the related receipt to its owner", "receipt",
            ("owner", "receipt-1"), ("peer", None, "receipt-1")),
    Example("field", "BOPLA: omit the internal field for members", "detail",
            ("staff", {"id": "first", "internal_note": "synthetic"}),
            ("member", {"id": "first"}, {"id": "first", "internal_note": "synthetic"})),
    Example("role", "BFLA: reserve the audit summary for auditors", "audit_summary",
            ("auditor", {"count": 2}), ("member", None, {"count": 2})),
    Example("tenant", "Tenant: return only the selected tenant's orders", "visible_orders",
            ("B", ["second"]), ("A", ["first", "third"], ["first", "second", "third"])),
    Example("approval", "Workflow: withhold the receipt until approval", "published_receipt",
            ("approved", "published"), ("pending", None, "published")),
)


def check(example, protected, comparison, *, explain=False):
    """A broken baseline must never count as detecting the missing control."""
    expected = example.baseline[1], example.restricted[1]
    actual = example.observe(protected)
    baseline, restricted = example.observe(comparison)
    if explain:
        print(f"Inputs: {example.baseline[0]}, {example.restricted[0]}")
        print(f"Expected: {expected!r}")
        print(f"Protected: {actual!r}")
        print(f"Comparison: {(baseline, restricted)!r}")
    if actual != expected:
        return "protected example differs from policy"
    if baseline != expected[0]:
        return "comparison baseline changed"
    if restricted == expected[1]:
        return "missing control went undetected"
    if restricted != example.restricted[2]:
        return "unexpected comparison result"
    return "OK"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=[item.control for item in EXAMPLES])
    args = parser.parse_args(argv)
    print("Synthetic reads only. No API calls or Postman results.")
    failed = False
    for item in EXAMPLES:
        if args.case and args.case != item.control:
            continue
        result = check(item, OrderBook(), OrderBook(omit=item.control), explain=bool(args.case))
        print(f"{item.control:9} {result} - {item.description}")
        failed |= result != "OK"
    print("OK means the policy matched and the missing control was detected.")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
