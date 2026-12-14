"""Apply scoped model edits while preserving the original artifact pair."""

from typing import Literal

from lxml import etree
from pydantic import BaseModel, Field

from studio.validation import parse


class AttributeEdit(BaseModel, extra="forbid"):
    file: Literal["scenario.xosc", "road.xodr"]
    xpath: str = Field(max_length=500)
    attribute: str = Field(max_length=100)
    value: str = Field(max_length=2000)


class Revision(BaseModel, extra="forbid"):
    edits: list[AttributeEdit] = Field(default_factory=list, max_length=50)
    xosc: str | None = None
    xodr: str | None = None

    def apply(self, files):
        changes = {}
        for file, xml in [("scenario.xosc", self.xosc), ("road.xodr", self.xodr)]:
            if xml is not None:
                changes[file] = parse(xml)
        for edit in self.edits:
            if edit.file not in changes:
                changes[edit.file] = parse(files[edit.file])
            root = changes[edit.file]
            matches = root.xpath(edit.xpath)
            if matches == [] and edit.xpath.startswith("/") and not edit.xpath.startswith("//"):
                # Models sometimes provide an absolute-looking path relative to the document root.
                matches = root.xpath("." + edit.xpath)
            if (
                not isinstance(matches, list)
                or len(matches) != 1
                or not isinstance(matches[0], etree._Element)
                or edit.attribute not in matches[0].attrib
            ):
                raise ValueError(
                    f"Edit must select one element with attribute {edit.attribute}: {edit.xpath}"
                )
            matches[0].set(edit.attribute, edit.value)
        updated = dict(files)
        for file, root in changes.items():
            updated[file] = etree.tostring(root, encoding="unicode", pretty_print=True)
        if updated == files:
            raise ValueError("The revision did not change either file")
        return updated["scenario.xosc"], updated["road.xodr"]
