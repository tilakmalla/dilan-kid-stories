from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from azure.cosmos.exceptions import CosmosHttpResponseError

from reactions_core import (  # noqa: E402
    MAX_ACTIONS_PER_IP_PER_STORY_PER_DAY,
    record_read,
    record_reaction,
    reserve_daily_action,
    validate_client_id,
)


class FakeContainer:
    def __init__(self):
        self.connection_string_available = True
        self.items = {
            "milo": {
                "id": "milo",
                "storySlug": "milo",
                "kind": "counts",
                "thumbsUp": 0,
                "heart": 0,
                "reads": 0,
            }
        }

    def read_item(self, item, partition_key):
        if item not in self.items:
            from azure.cosmos.exceptions import CosmosResourceNotFoundError

            raise CosmosResourceNotFoundError(status_code=404, message="not found")
        return dict(self.items[item])

    def create_item(self, item):
        self.items[item["id"]] = dict(item)
        return dict(item)

    def patch_item(self, item, partition_key, patch_operations, filter_predicate):
        current = self.items[item]["count"]
        if current >= MAX_ACTIONS_PER_IP_PER_STORY_PER_DAY:
            raise CosmosHttpResponseError(status_code=412, message="limit")
        self.items[item]["count"] += patch_operations[0]["value"]
        return dict(self.items[item])

    def execute_item_batch(self, batch_operations, partition_key):
        vote_operation, patch_operation = batch_operations
        vote = dict(vote_operation[1][0] if vote_operation[0] == "create" else vote_operation[1][1])
        self.items[vote["id"]] = vote
        patch_path = patch_operation[1][1][0]["path"].lstrip("/")
        self.items["milo"][patch_path] += patch_operation[1][1][0]["value"]


class ReactionTests(unittest.TestCase):
    def setUp(self):
        import os

        os.environ["COSMOS_CONNECTION_STRING"] = (
            "AccountEndpoint=https://example.invalid/;AccountKey=test-key;"
        )

    def tearDown(self):
        import os

        os.environ.pop("COSMOS_CONNECTION_STRING", None)

    def test_validates_canonical_uuidv4_reader_id(self):
        reader_id = "123e4567-e89b-42d3-a456-426614174000"
        self.assertEqual(validate_client_id(reader_id), reader_id)
        with self.assertRaises(ValueError):
            validate_client_id("not-a-reader-id")

    def test_reaction_is_recorded_once_per_reader(self):
        container = FakeContainer()
        reader_id = "123e4567-e89b-42d3-a456-426614174000"

        first = record_reaction(container, "milo", "heart", reader_id)
        second = record_reaction(container, "milo", "heart", reader_id)

        self.assertEqual(first["counts"]["heart"], 1)
        self.assertEqual(second["counts"]["heart"], 1)
        self.assertTrue(second["selected"]["heart"])

    def test_read_is_recorded_once_per_reader_per_day(self):
        container = FakeContainer()
        reader_id = "123e4567-e89b-42d3-a456-426614174000"

        first = record_read(container, "milo", reader_id)
        second = record_read(container, "milo", reader_id)

        self.assertEqual(first["counts"]["reads"], 1)
        self.assertEqual(second["counts"]["reads"], 1)

    def test_daily_ip_limit_blocks_excess_writes(self):
        container = FakeContainer()
        self.assertTrue(reserve_daily_action(container, "milo", "192.0.2.1"))
        rate_item = next(item for key, item in container.items.items() if key.startswith("rate-"))
        rate_item["count"] = MAX_ACTIONS_PER_IP_PER_STORY_PER_DAY

        self.assertFalse(reserve_daily_action(container, "milo", "192.0.2.1"))
        self.assertNotIn("192.0.2.1", rate_item["id"])


if __name__ == "__main__":
    unittest.main()
