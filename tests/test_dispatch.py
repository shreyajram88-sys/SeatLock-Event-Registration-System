import pytest


def register(api, event):
    return api.post(f"/api/events/{event.pk}/register")


@pytest.mark.django_db
def test_worker_is_kicked_only_after_commit(
    as_user, attendee, make_event, kick, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        register(as_user(attendee), make_event())
        kick.assert_not_called()
    kick.assert_called_once()


@pytest.mark.django_db
def test_broker_failure_does_not_fail_the_request(
    as_user, attendee, make_event, kick, django_capture_on_commit_callbacks
):
    kick.side_effect = ConnectionError("redis down")
    with django_capture_on_commit_callbacks(execute=True):
        response = register(as_user(attendee), make_event())
    assert response.status_code == 201
