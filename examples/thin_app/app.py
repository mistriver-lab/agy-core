"""Minimal sample business module for Layer 3 (`examples/thin_app`)."""


def greet(name: str) -> str:
    return f"Hello from Layer 3 thin_app, {name}!"


if __name__ == "__main__":
    print(greet("AGY Core"))
