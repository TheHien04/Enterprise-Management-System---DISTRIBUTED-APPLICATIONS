from uuid import UUID

from udpt_common.event_ids import stable_source_event_id
from udpt_common.kafka_events import event_partition_key


def test_stable_source_event_id_is_repeatable_and_scoped_to_occurrence():
    contract_id = stable_source_event_id("CONTRACT_EXPIRING", "contract-1", "2026-12-31")

    assert contract_id == stable_source_event_id("CONTRACT_EXPIRING", "contract-1", "2026-12-31")
    assert contract_id != stable_source_event_id("PRICE_LIST_EXPIRING", "contract-1", "2026-12-31")
    assert contract_id != stable_source_event_id("CONTRACT_EXPIRING", "contract-1", "2027-12-31")
    assert UUID(contract_id).version == 5


def test_events_for_the_same_aggregate_share_a_partition_key():
    first = event_partition_key({"entity_id": "contract-1"}, "event-1")
    later = event_partition_key({"entity_id": "contract-1"}, "event-2")
    other = event_partition_key({"entity_id": "contract-2"}, "event-3")

    assert first == later == b"contract-1"
    assert other == b"contract-2"
