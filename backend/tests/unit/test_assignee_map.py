from udpt_common.assignee_map import resolve_assignee_user


def test_sales_staff_reviewer_is_not_the_submitter():
    assert resolve_assignee_user("SALES_STAFF", "sale01") == "sale02"
    assert resolve_assignee_user("SALES_STAFF", "sale02") == "sale01"


def test_non_sales_step_uses_its_configured_demo_assignee():
    assert resolve_assignee_user("SALES_MANAGER", "sale01") == "manager01"


def test_oidc_steps_require_configured_idp_user_ids(monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "oidc")
    monkeypatch.setenv("WORKFLOW_ROLE_ASSIGNEES_JSON", '{"SALES_MANAGER":"manager-sub"}')
    monkeypatch.setenv("WORKFLOW_SALES_REVIEWER_IDS", "submitter-sub,reviewer-sub")

    assert resolve_assignee_user("SALES_MANAGER", "submitter-sub") == "manager-sub"
    assert resolve_assignee_user("SALES_STAFF", "submitter-sub") == "reviewer-sub"


def test_oidc_steps_fail_closed_when_assignees_are_not_configured(monkeypatch):
    import pytest
    from udpt_common.exceptions import ValidationError

    monkeypatch.setenv("AUTH_MODE", "oidc")
    monkeypatch.setenv("WORKFLOW_ROLE_ASSIGNEES_JSON", "{}")
    monkeypatch.setenv("WORKFLOW_SALES_REVIEWER_IDS", "")

    with pytest.raises(ValidationError, match="Configure at least two"):
        resolve_assignee_user("SALES_STAFF", "subject-id")
