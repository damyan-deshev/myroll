from fastapi.testclient import TestClient

from backend.app.factory import create_app
from backend.tests.test_api import _create_campaign, _image_bytes


def test_allowing_image_does_not_publish_and_private_images_stay_blocked(migrated_settings):
    with TestClient(create_app(migrated_settings), base_url="http://127.0.0.1:8000") as client:
        campaign = _create_campaign(client)
        asset = client.post(
            f"/api/campaigns/{campaign['id']}/assets/upload",
            files={"file": ("clue.png", _image_bytes(), "image/png")},
        ).json()
        before = client.get("/api/player-display").json()
        assert client.post("/api/player-display/show-image", json={"asset_id": asset["id"]}).status_code == 400
        allowed = client.patch(f"/api/assets/{asset['id']}/visibility", json={"visibility": "public_displayable"})
        assert allowed.status_code == 200
        assert allowed.json()["visibility"] == "public_displayable"
        assert client.get("/api/player-display").json() == before
        shown = client.post("/api/player-display/show-image", json={"asset_id": asset["id"]})
        assert shown.status_code == 200
        assert shown.json()["payload"]["asset_id"] == asset["id"]
        assert client.patch(f"/api/assets/{asset['id']}/visibility", json={"visibility": "everyone"}).status_code == 422
        assert client.patch(f"/api/assets/{asset['id']}/visibility", json={"visibility": "private"}).status_code == 200
        assert client.post("/api/player-display/show-image", json={"asset_id": asset["id"]}).status_code == 400
