"""Custom exceptions for the Inventory, Sales and Profit Management System.

Every exception inherits from ``InventoryError`` (which is a ``ValueError``), so
the interface can catch one type and show a clear, friendly message.
"""


class InventoryError(ValueError):
    """Base class for all business-rule errors raised by the system."""


class ValidationError(InventoryError):
    """Raised when user input breaks a validation rule (empty, negative, wrong type)."""


class ProductNotFoundError(InventoryError):
    """Raised when a product code does not exist in the database."""


class DuplicateProductError(InventoryError):
    """Raised when a product code is already registered."""


class InsufficientStockError(InventoryError):
    """Raised when a sale asks for more units than are in stock."""


class ProductInUseError(InventoryError):
    """Raised when deleting a product that already has sales or purchases."""
