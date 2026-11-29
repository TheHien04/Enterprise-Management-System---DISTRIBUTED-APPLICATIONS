"""Resolve workflow assignees from explicit identity-provider subject mappings."""

import json
import os

from udpt_common.exceptions import ValidationError

ROLE_DEFAULT_USER: dict[str, str] = {
    "SALES_MANAGER": "manager01",
    "LEGAL": "legal01",
    "ACCOUNTING": "account01",
    "DIRECTOR": "director01",
    "OPERATIONS": "ops01",
    "ADMIN": "admin01",
}

SALES_STAFF_REVIEWERS = ("sale01", "sale02")


def _oidc_assignee_map() -> tuple[dict[str, str], tuple[str, ...]]:
    try:
        role_defaults = json.loads(os.getenv("WORKFLOW_ROLE_ASSIGNEES_JSON", "{}"))
    except json.JSONDecodeError as exc:
        raise ValidationError("WORKFLOW_ROLE_ASSIGNEES_JSON must be valid JSON") from exc
    if not isinstance(role_defaults, dict) or any(
        not isinstance(role, str) or not isinstance(user_id, str) or not user_id.strip()
        for role, user_id in role_defaults.items()
    ):
        raise ValidationError("Workflow role assignees must map roles to non-empty user IDs")

    sales_reviewers = tuple(
        item.strip()
        for item in os.getenv("WORKFLOW_SALES_REVIEWER_IDS", "").split(",")
        if item.strip()
    )
    return role_defaults, sales_reviewers


def resolve_assignee_user(role: str, submitted_by: str) -> str:
    if os.getenv("AUTH_MODE", "demo").lower() == "oidc":
        role_defaults, sales_reviewers = _oidc_assignee_map()
        if role == "SALES_STAFF":
            if len(set(sales_reviewers)) < 2:
                raise ValidationError("Configure at least two WORKFLOW_SALES_REVIEWER_IDS for OIDC")
            reviewer = next(
                (user_id for user_id in sales_reviewers if user_id != submitted_by), None
            )
            if not reviewer:
                raise ValidationError(
                    "No independent sales reviewer is configured for this submitter"
                )
            return reviewer
        user_id = role_defaults.get(role)
        if not user_id:
            raise ValidationError(f"No OIDC workflow assignee configured for role {role}")
        return user_id

    if role == "SALES_STAFF":
        return next(
            (reviewer for reviewer in SALES_STAFF_REVIEWERS if reviewer != submitted_by),
            SALES_STAFF_REVIEWERS[0],
        )
    return ROLE_DEFAULT_USER.get(role, submitted_by)
