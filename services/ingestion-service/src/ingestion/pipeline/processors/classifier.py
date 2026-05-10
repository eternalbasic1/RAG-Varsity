from typing import TypedDict


class Classified(TypedDict):
    text: list[dict]
    tables: list[dict]
    images: list[dict]


def classify_elements(elements: list[dict]) -> Classified:
    result: Classified = {"text": [], "tables": [], "images": []}
    for el in elements:
        t = el.get("type", "")
        if t == "Table":
            result["tables"].append(el)
        elif t == "Image":
            result["images"].append(el)
        else:
            result["text"].append(el)
    return result
