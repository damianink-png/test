"""Verify the browser interface served by the compiled Windows launcher."""

import json
import sys
from urllib.request import urlopen


def main(address: str) -> None:
    with urlopen(f"{address}config", timeout=10) as response:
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
    print("The Windows launcher served the Polish UI with Office uploads and the technical profile.")


if __name__ == "__main__":
    main(sys.argv[1])
