import pytest
from fleetrca import cli


def test_cli_rejects_unknown_command():
    with pytest.raises(SystemExit):
        cli.main(["not-a-command"])
