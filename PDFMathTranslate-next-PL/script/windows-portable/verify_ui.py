"""Verify the browser interface served by the compiled Windows launcher."""

import json
import sys
from contextlib import closing
from http.client import HTTPConnection
from urllib.parse import urlsplit


def main(address: str) -> None:
    port = urlsplit(address).port
    with closing(HTTPConnection("127.0.0.1", port, timeout=10)) as connection:
        connection.request("GET", "/config")
        with connection.getresponse() as response:
            assert response.status == 200, "The local GUI config could not be loaded"
            components = json.load(response)["components"]

    locale_selectors = [
        component["props"]
        for component in components
        if component["type"] == "dropdown"
        and ["Polski", "pl"] in component["props"].get("choices", [])
    ]
    assert any(props.get("value") == "pl" for props in locale_selectors), (
        "Expected a Polish UI locale",
        [(props.get("label"), props.get("value")) for props in locale_selectors],
    )

    formats = {".pdf", ".xlsx", ".xlsm", ".docx", ".pptx", ".csv", ".txt"}
    assert any(
        formats <= set(component["props"].get("file_types") or [])
        for component in components
        if component["type"] == "file"
    ), "The file input is missing supported formats"

    profiles = [
        component["props"]
        for component in components
        if component["type"] == "checkbox"
        and str(component["props"].get("label")).startswith(
            ("Automatic technical profile", "Automatyczny profil techniczny")
        )
    ]
    assert any(props.get("value") is True for props in profiles), (
        "Expected the technical profile to be enabled",
        profiles,
    )
    gemma = {"gemma3:4b", "gemma3:12b"}
    assert any(
        gemma <= {choice[-1] for choice in component["props"].get("choices", [])}
        for component in components
        if component["type"] == "dropdown"
        and component["props"].get("allow_custom_value")
    ), "The Ollama selector is missing the Gemma model options"
    assert any(
        component["props"].get("value") in (
            "Download selected Gemma model", "Pobierz wybrany model Gemma"
        )
        for component in components
        if component["type"] == "button"
    ), "The Ollama download button is missing"
    print("The Windows launcher served the Polish UI with both Gemma models, Office uploads and the technical profile.")


if __name__ == "__main__":
    main(sys.argv[1])
