from pathlib import Path
from typing import BinaryIO

from pypdf import PageObject, PdfReader


class PdfExtractor:
    """Reads the text of a PDF together with the URLs behind its clickable links."""

    def __init__(self, file: str | Path | BinaryIO) -> None:
        # A path or an open binary file (such as UploadFile.file): PdfReader takes both.
        # Raises pypdf.errors.PdfReadError when the file is not a readable PDF.
        self._reader = PdfReader(file)

    def extract_text(self) -> str:
        """The visible text of every page, then a "Links:" list of the embedded URLs."""
        text = "\n\n".join(page.extract_text() for page in self._reader.pages)
        links = self.extract_links()
        if links:
            text += "\n\nLinks:\n" + "\n".join(f"- {link}" for link in links)
        return text

    def extract_links(self) -> list[str]:
        """URLs behind clickable text or icons, which page.extract_text() does not return."""
        links = [link for page in self._reader.pages for link in self._page_links(page)]
        return list(dict.fromkeys(links))  # drop duplicates, keep the order

    @staticmethod
    def _page_links(page: PageObject) -> list[str]:
        links: list[str] = []
        for annotation in page.annotations or []:  # None when the page has no annotations
            annotation = annotation.get_object()  # PDF objects are references: resolve them
            if annotation.get("/Subtype") != "/Link":
                continue  # a comment, highlight or form field
            action = annotation.get("/A")
            if action is None:
                continue  # a jump to another page of the same PDF, not a URL
            uri = action.get_object().get("/URI")
            if uri:
                links.append(str(uri))
        return links
