import os
import tomllib

import pytest

from rics.env.interpolation import UnsetVariableError, Variable, replace_in_string


@pytest.mark.parametrize(
    "s, expected",
    [
        ("", ""),
        ("no vars!", "no vars!"),
        (
            "${ ENV_VAR0 \t} exists, but ${  ENV_VAR100  :not this} one",
            "VALUE0 exists, but not this one",
        ),
    ],
)
def test_interpolate_environment_variables_default_args(s, expected):
    os.environ["ENV_VAR0"] = "VALUE0"
    os.environ["ENV_VAR1"] = "VALUE1"
    assert replace_in_string(s) == expected


@pytest.mark.parametrize(
    "s, expected, kwargs",
    [
        ("${ENV_VAR0:${ENV_VAR0}}", ValueError, dict(allow_nested=False)),
        ("${HACKY}", "${NESTED}", dict(allow_nested=False)),
        ("${NOT_SET:}", UnsetVariableError, dict(allow_blank=False)),
        ("${BLANK}", "", dict(allow_blank=True)),
        ("${BLANK}", UnsetVariableError, dict(allow_blank=False)),
        ("${BLANK:${ BLANK }}", UnsetVariableError, dict()),
        ("${BLANK:${ NOT_SET }}", UnsetVariableError, dict()),
    ],
)
def test_interpolate_environment_variables(s, expected, kwargs):
    os.environ["ENV_VAR0"] = "VALUE0"
    os.environ["BLANK"] = " "
    os.environ["HACKY"] = "${NESTED}"

    try:
        actual = replace_in_string(s, **kwargs)
    except (ValueError, UnsetVariableError, NotImplementedError) as e:
        actual = e  # type: ignore

    if isinstance(actual, str):
        assert actual == expected
        return

    assert isinstance(actual, expected)


def test_postprocess_toml_string(monkeypatch):
    path = r'C:\temp\new "folder"'
    monkeypatch.setenv("DATA_DIR", path)

    def escape(value: str, variable: Variable) -> str:
        assert variable.name == "DATA_DIR"
        return value.replace("\\", "\\\\").replace('"', '\\"')

    text = replace_in_string('data_dir = "${DATA_DIR}"', postprocess=escape)
    assert tomllib.loads(text)["data_dir"] == path


def test_postprocess_nested_default(monkeypatch):
    monkeypatch.delenv("OUTER", raising=False)
    monkeypatch.setenv("INNER", " value ")
    calls = []

    def record(value: str, variable: Variable) -> str:
        calls.append((value, variable))
        return str(len(calls))

    token = "${OUTER:${INNER}}"
    assert replace_in_string(f"{token}/{token}", postprocess=record) == "1/2"
    assert calls == [("value", Variable("OUTER", "${INNER}", token))] * 2


def test_postprocess_does_not_revisit_inserted_text(monkeypatch):
    monkeypatch.setenv("FIRST", "a")
    monkeypatch.setenv("SECOND", "b")
    text = replace_in_string("${FIRST} ${SECOND}", postprocess=lambda value, _: value + "${SECOND}")
    assert text == "a${SECOND} b${SECOND}"


def test_postprocess_only_substitutes_parsed_occurrences(monkeypatch):
    monkeypatch.setenv("KEY", "ok")
    text = "${invalid-name:${KEY}} ${KEY}"
    assert replace_in_string(text, postprocess=lambda value, _: value.upper()) == "${invalid-name:${KEY}} OK"


def test_postprocess_respects_blank_policy(monkeypatch):
    monkeypatch.setenv("BLANK", " ")
    with pytest.raises(UnsetVariableError):
        replace_in_string("${BLANK}", postprocess=lambda *_: "fallback")
    assert replace_in_string("${BLANK}", allow_blank=True, postprocess=lambda *_: "fallback") == "fallback"
