"""Lists the components of a page and remembers which element each component_id stands for."""

from collections import Counter
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from playwright.async_api import ElementHandle, Page
from playwright.async_api import Error as PlaywrightError

from app.tools.browser_pilot.exceptions import ComponentNotFoundError, UrlNotAllowedError
from app.tools.browser_pilot.schemas import Component
from app.tools.browser_pilot.url_guard import check_opened_url

MAX_COMPONENTS = 500

# Returns the visible, enabled elements a user can interact with, also inside shadow roots.
FIND_ELEMENTS = """
(max) => {
  const selector = [
    "a[href]", "button", "input:not([type=hidden])", "select", "textarea", "summary",
    "[contenteditable='']", "[contenteditable=true]", "[onclick]",
    ...["button", "link", "checkbox", "radio", "switch", "tab", "menuitem", "option",
        "combobox", "textbox", "searchbox"].map((role) => `[role=${role}]`),
  ].join(",");
  const visible = (el) =>
    el.getClientRects().length > 0 && el.checkVisibility({ visibilityProperty: true });
  // Styled checkboxes hide the real input and show only its label.
  const usable = (el) =>
    visible(el) || (["checkbox", "radio"].includes(el.type) && [...el.labels].some(visible));
  const found = [];
  const walk = (root) => {
    for (const el of root.querySelectorAll("*")) {
      if (found.length >= max) return;
      if (el.matches(selector) && usable(el) && !el.matches(":disabled, [aria-disabled=true]"))
        found.push(el);
      if (el.shadowRoot) walk(el.shadowRoot);
    }
  };
  walk(document);
  return found;
}
"""

DESCRIBE_ELEMENTS = """
(elements) => elements.map((el) => {
  const clean = (text) => (text || "").replace(/\\s+/g, " ").trim().slice(0, 200);
  const tag = el.tagName.toLowerCase();
  const type = ["input", "button"].includes(tag) ? el.type : null;
  const isButton = ["submit", "button", "reset", "image"].includes(type);
  const isToggle = ["checkbox", "radio"].includes(type);
  const isField = tag === "textarea" || tag === "select" || (tag === "input" && !isButton);
  const inputRole = isButton ? "button" : isToggle ? type : "input";
  const role = el.getAttribute("role") || {
    a: "link", button: "button", summary: "button", select: "select", textarea: "input",
    input: inputRole,
  }[tag] || (el.isContentEditable ? "input" : "button");
  const labelledBy = (el.getAttribute("aria-labelledby") || "").split(/\\s+/).filter(Boolean)
    .map((id) => el.getRootNode().getElementById?.(id)?.textContent).join(" ");
  // A label around a <select> also contains its options: leave those out.
  const labelText = (label) => {
    const copy = label.cloneNode(true);
    copy.querySelectorAll("select, textarea, script, style").forEach((child) => child.remove());
    return copy.textContent;
  };
  const label = [
    labelledBy, el.getAttribute("aria-label"), [...(el.labels || [])].map(labelText).join(" "),
    isField ? "" : el.innerText, isButton ? el.value : "", el.getAttribute("placeholder"),
    el.getAttribute("title"), el.getAttribute("alt"), el.querySelector("img[alt]")?.alt,
    el.getAttribute("name"),
  ].map(clean).find(Boolean) || "";
  return {
    html_id: el.id,
    role, tag, label, type,
    name: el.getAttribute("name"),
    placeholder: el.getAttribute("placeholder"),
    href: tag === "a" ? el.href : null,
    value: isField && !isToggle && type !== "password" ? el.value.slice(0, 200) : null,
    checked: isToggle ? el.checked : null,
    options: tag === "select" ? [...el.options].slice(0, 300).map((o) => clean(o.text)) : null,
  };
})
"""

type ComponentKey = tuple[str | None, ...]


@dataclass(frozen=True)
class _Found:
    key: ComponentKey  # what the element looks like, to recognize it if the page redraws it
    nth: int  # its place among the elements with the same key
    info: dict[str, Any]
    element: ElementHandle


@dataclass(frozen=True)
class _Registered:
    key: ComponentKey
    is_unique: bool
    element: ElementHandle


class ComponentRegistry:
    """One per browser session. The same element keeps its id in later snapshots."""

    def __init__(self, allow_private: bool) -> None:
        self._allow_private = allow_private
        self._ids: dict[tuple[ComponentKey, int], str] = {}
        self._counts: Counter[str] = Counter()
        self._current: dict[str, _Registered] = {}

    async def snapshot(self, page: Page) -> list[Component]:
        """List the page's components. Ids of components that are gone stop working."""
        found = await self._scan(page)
        key_counts = Counter(item.key for item in found)
        self._current = {}
        components = []
        for item in found:
            component_id = self._id_for(item)
            self._current[component_id] = _Registered(
                item.key, key_counts[item.key] == 1, item.element
            )
            components.append(Component(component_id=component_id, **item.info))
        return components

    async def resolve(self, page: Page, component_id: str) -> ElementHandle:
        """The element behind an id, found again if the page has redrawn it since."""
        registered = self._current.get(component_id)
        if registered is None:
            raise ComponentNotFoundError(component_id)
        try:
            if await registered.element.evaluate("(el) => el.isConnected"):
                return registered.element
        except PlaywrightError:
            pass  # the page it was on is gone

        # Never guess between look-alikes: the wrong "Delete" button could be clicked.
        matches = [item for item in await self._scan(page) if item.key == registered.key]
        if not registered.is_unique or len(matches) != 1:
            raise ComponentNotFoundError(component_id)
        self._current[component_id] = _Registered(registered.key, True, matches[0].element)
        return matches[0].element

    def _id_for(self, item: _Found) -> str:
        identity = (item.key, item.nth)
        if identity not in self._ids:
            role = item.info["role"]
            self._counts[role] += 1
            self._ids[identity] = f"{role}_{self._counts[role]}"
        return self._ids[identity]

    async def _scan(self, page: Page) -> list[_Found]:
        page_address = urlsplit(page.url)._replace(query="", fragment="").geturl()
        found: list[_Found] = []
        seen: Counter[ComponentKey] = Counter()
        for frame in page.frames:
            try:
                await check_opened_url(frame.url or "about:blank", self._allow_private)
                handle = await frame.evaluate_handle(FIND_ELEMENTS, MAX_COMPONENTS - len(found))
                infos = await handle.evaluate(DESCRIBE_ELEMENTS)
                properties = await handle.get_properties()
            except PlaywrightError, UrlNotAllowedError:
                if frame == page.main_frame:
                    raise
                continue  # an embedded frame that is gone or not allowed
            for index, info in enumerate(infos):
                element = properties[str(index)].as_element()
                if element is None:
                    continue
                key = (
                    page_address,
                    frame.name,
                    info.pop("html_id"),
                    *(info[field] for field in ("role", "tag", "type", "name", "label", "href")),
                )
                found.append(_Found(key, seen[key], info, element))
                seen[key] += 1
        return found
