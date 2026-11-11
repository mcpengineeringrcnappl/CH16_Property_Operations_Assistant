"""Chapter 16 domain acceptance checks."""
import jsonschema
import pytest
from companion.config import PROFILE, domain
from companion.policy import DomainError


def record_fixture():
    return {**PROFILE["records"][0], "version": 1, "source": "sandbox://fixture", "observed_at": "2026-11-10"}


def test_capabilities_return_distinct_typed_property_results():
    record = record_fixture()
    results = {}
    for descriptor in PROFILE["capabilities"]:
        handler, _ = domain.CAPABILITIES[descriptor["name"]]
        results[descriptor["name"]] = handler(record, descriptor["example_parameters"])
    assert results["maintenance_request_draft"].allowed
    assert results["maintenance_request_draft"].proposed_patch == {"work_order_state": "draft_reviewed"}
    assert results["lease_resource_retrieval"].lease_reference == "synthetic-lease"
    assert results["vendor_availability"].vendors[0].available
    assert results["policy_guided_prompts"].version == "1.0"
    assert len({type(result) for result in results.values()}) == len(PROFILE["capabilities"])


def test_vendor_and_maintenance_rules_deny_unavailable_trade():
    record = record_fixture()
    result = domain.vendor_availability(record, {"trade": "plumbing"})
    draft = domain.maintenance_request_draft(record, {"trade": "plumbing", "description": "Inspect sink"})
    assert not result.allowed
    assert not draft.allowed
    assert draft.proposed_patch == {}
    assert not domain.evaluate(record, PROFILE["denied_parameters"])["allowed"]


def test_policy_prompt_keeps_external_action_out_of_scope():
    result = domain.policy_guided_prompts(record_fixture(), {"workflow": "maintenance_review"})
    assert result.workflow == "maintenance_review"
    assert any("Do not contact tenants or vendors" in item for item in result.instructions)


def test_capability_schemas_reject_undeclared_inputs():
    for descriptor in PROFILE["capabilities"]:
        jsonschema.validate(descriptor["example_parameters"], descriptor["parameter_schema"])
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({"untrusted_command": "run anything"}, descriptor["parameter_schema"])


def test_all_domain_entities_and_capabilities_are_declared():
    assert PROFILE["chapter"] == 16
    assert len(PROFILE["entities"]) >= 4
    assert len(PROFILE["capabilities"]) == 4
    jsonschema.validate(PROFILE["records"][0]["data"], PROFILE["record_schema"])
