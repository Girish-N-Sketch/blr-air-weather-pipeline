import base64

from make_env import ROOT, fill


def test_every_placeholder_is_replaced_with_a_different_value():
    values = dict(
        line.split("=", 1)
        for line in fill((ROOT / ".env.example").read_text()).splitlines()
        if "=" in line and not line.startswith("#")
    )
    assert "change-me" not in values.values()
    generated = [v for k, v in values.items() if k.endswith(("PASSWORD", "SECRET", "KEY"))]
    assert len(generated) == len(set(generated)) == 5
    assert len(base64.urlsafe_b64decode(values["AIRFLOW_FERNET_KEY"])) == 32
