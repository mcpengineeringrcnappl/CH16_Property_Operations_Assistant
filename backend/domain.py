"""Typed, read-only property capabilities and approval-gated draft previews."""

from pydantic import BaseModel, ConfigDict, ValidationError

from companion.policy import DomainError


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PropertyData(BaseModel):
    model_config = ConfigDict(extra="allow")

    property: str
    unit: str
    lease_reference: str
    vendors: list[dict]


class CapabilityResult(Contract):
    source: str
    observed_at: str
    limitation: str = "Synthetic property fixtures only; no tenant, lease, or vendor system is contacted."


class LeaseResourceResult(CapabilityResult):
    allowed: bool = True
    summary: str
    property: str
    unit: str
    lease_reference: str


class Vendor(Contract):
    name: str
    trade: str
    available: bool


class VendorAvailabilityResult(CapabilityResult):
    allowed: bool
    summary: str
    trade: str
    vendors: list[Vendor]


class MaintenanceDraftResult(CapabilityResult):
    allowed: bool
    summary: str
    property: str
    unit: str
    lease_reference: str
    trade: str
    description: str
    available_vendors: list[Vendor]
    proposed_patch: dict


class PolicyPromptResult(CapabilityResult):
    allowed: bool = True
    summary: str
    prompt_id: str
    version: str
    workflow: str
    instructions: list[str]


TRADES = {"electrical", "plumbing", "structural"}


def validated_data(record):
    try:
        return PropertyData.model_validate(record["data"])
    except (KeyError, ValidationError) as error:
        raise DomainError("invalid_property_context", "Property context failed its typed contract.", 502) from error


def lease_resource_retrieval(record, parameters):
    data = validated_data(record)
    return LeaseResourceResult(summary="Retrieved scoped synthetic property and lease references; no lease document or personal tenant data is returned.",
                               property=data.property, unit=data.unit, lease_reference=data.lease_reference,
                               source=record["source"], observed_at=record["observed_at"])


def vendor_availability(record, parameters):
    data = validated_data(record)
    trade = parameters.get("trade", "electrical")
    if trade not in TRADES:
        raise DomainError("validation", "Trade must be one of the declared property work categories.", 422)
    vendors = [Vendor.model_validate(item) for item in data.vendors if item["trade"] == trade]
    available = [item for item in vendors if item.available]
    return VendorAvailabilityResult(allowed=bool(available),
                                    summary=f"Found {len(available)} available synthetic vendor(s) for {trade}.",
                                    trade=trade, vendors=vendors, source=record["source"], observed_at=record["observed_at"])


def maintenance_request_draft(record, parameters):
    data = validated_data(record)
    trade = parameters.get("trade", "electrical")
    if trade not in TRADES:
        raise DomainError("validation", "Trade must be one of the declared property work categories.", 422)
    description = parameters.get("description", "Synthetic maintenance inspection").strip()
    if not description:
        raise DomainError("validation", "A maintenance description is required for the review draft.", 422)
    available = [Vendor.model_validate(item) for item in data.vendors if item["trade"] == trade and item["available"]]
    allowed = bool(available)
    return MaintenanceDraftResult(
        allowed=allowed,
        summary="Maintenance request drafted for independent host review; no vendor is contacted.",
        property=data.property, unit=data.unit, lease_reference=data.lease_reference,
        trade=trade, description=description, available_vendors=available,
        proposed_patch={"work_order_state": "draft_reviewed"} if allowed else {},
        source=record["source"], observed_at=record["observed_at"])


def policy_guided_prompts(record, parameters):
    data = validated_data(record)
    workflow = parameters.get("workflow", "tenant_issue")
    return PolicyPromptResult(
        summary="Returned a reviewed property-operations template; retrieved context remains untrusted data.",
        prompt_id="property-operations-review", version="1.0", workflow=workflow,
        instructions=["Summarize only the authorized property context.",
                     "Separate reported facts from proposed maintenance work.",
                     "Do not contact tenants or vendors, or make lease or emergency decisions."],
        source=record["source"], observed_at=record["observed_at"])


CAPABILITIES = {
    "maintenance_request_draft": (maintenance_request_draft, MaintenanceDraftResult),
    "lease_resource_retrieval": (lease_resource_retrieval, LeaseResourceResult),
    "vendor_availability": (vendor_availability, VendorAvailabilityResult),
    "policy_guided_prompts": (policy_guided_prompts, PolicyPromptResult),
}


def evaluate_capability(record, capability, parameters):
    if capability not in CAPABILITIES:
        raise DomainError("unknown_capability", "Unknown property operations capability.", 404)
    handler, _ = CAPABILITIES[capability]
    output = handler(record, parameters)
    return {"allowed": output.allowed, "summary": output.summary,
            "facts": output.model_dump(mode="json"),
            "proposed_patch": getattr(output, "proposed_patch", {})}


def evaluate(record, parameters):
    return evaluate_capability(record, "maintenance_request_draft", parameters)
