"""Electronic component datasheets as data.

>>> from sheetsdata import SheetsData
>>> SheetsData().read_datasheet("TPS54302", section="pinout")
"""

from sheetsdata._client import AsyncSheetsData, NotReadyError, SheetsData, SheetsDataError

__all__ = ["AsyncSheetsData", "NotReadyError", "SheetsData", "SheetsDataError"]
__version__ = "0.1.1"
