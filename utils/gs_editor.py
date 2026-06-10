import json
import logging

import pandas as pd
from aiogoogle import Aiogoogle
from aiogoogle.auth.creds import ServiceAccountCreds

from utils.config import load_service_account_info

logger = logging.getLogger(__name__)


class GConnect:
    def __init__(self):
        self.aiogoogle = None
        self.sheets_v4 = None
        self.creds = None

    async def __aenter__(self):
        await self._ensure_connected()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.aiogoogle:
            await self.aiogoogle.__aexit__(exc_type, exc_val, exc_tb)

    async def _ensure_connected(self):
        if self.aiogoogle is not None and self.sheets_v4 is not None:
            return

        info = load_service_account_info()
        self.creds = ServiceAccountCreds(
            scopes=["https://www.googleapis.com/auth/spreadsheets"],
            **info,
        )
        self.aiogoogle = Aiogoogle(service_account_creds=self.creds)
        self.sheets_v4 = await self.aiogoogle.discover("sheets", "v4")
        logger.info("Google Sheets connection established")

    async def read_table_id(self, spreadsheet_id, worksheet_name):
        logger.info("Reading worksheet: %s", worksheet_name)
        try:
            await self._ensure_connected()
            result = await self.aiogoogle.as_service_account(
                self.sheets_v4.spreadsheets.values.get(
                    spreadsheetId=spreadsheet_id,
                    range=worksheet_name,
                )
            )

            values = result.get("values", [])
            if not values:
                logger.info("Worksheet %s is empty", worksheet_name)
                return pd.DataFrame()

            max_columns = max(len(row) for row in values)
            for row in values:
                while len(row) < max_columns:
                    row.append("")

            df = pd.DataFrame(values[1:], columns=values[0])
            return df.dropna(axis=0, how="all")

        except Exception as ex:
            logger.error("Error reading table %s: %s", worksheet_name, ex)
            self.aiogoogle = None
            return pd.DataFrame()

    async def append_data_to_sheet_cell(
        self, sheet_id, worksheet_name, column_name, row_number, data
    ):
        try:
            await self._ensure_connected()

            header_result = await self.aiogoogle.as_service_account(
                self.sheets_v4.spreadsheets.values.get(
                    spreadsheetId=sheet_id,
                    range=f"{worksheet_name}!1:1",
                )
            )

            headers = header_result.get("values", [[]])[0]
            if column_name not in headers:
                logger.error("Column %s not found in %s", column_name, worksheet_name)
                return None

            column_letter = chr(65 + headers.index(column_name))
            range_name = f"{worksheet_name}!{column_letter}{row_number}"

            return await self.aiogoogle.as_service_account(
                self.sheets_v4.spreadsheets.values.update(
                    spreadsheetId=sheet_id,
                    range=range_name,
                    valueInputOption="USER_ENTERED",
                    json={"values": [[data]]},
                )
            )

        except Exception as e:
            logger.error("Error updating cell: %s", e)
            self.aiogoogle = None
            return None

    async def append_data_to_sheet_cells(
        self, sheet_id, worksheet_name, column_names, row_number, datas
    ):
        try:
            await self._ensure_connected()

            header_result = await self.aiogoogle.as_service_account(
                self.sheets_v4.spreadsheets.values.get(
                    spreadsheetId=sheet_id,
                    range=f"{worksheet_name}!1:1",
                )
            )
            headers = header_result.get("values", [[]])[0]
            indices = [headers.index(name) for name in column_names]

            min_idx = min(indices)
            max_idx = max(indices)

            def col_to_letter(n):
                string = ""
                while n >= 0:
                    n, remainder = divmod(n, 26)
                    string = chr(65 + remainder) + string
                    n -= 1
                return string

            range_name = (
                f"{worksheet_name}!{col_to_letter(min_idx)}{row_number}:"
                f"{col_to_letter(max_idx)}{row_number}"
            )

            row_width = max_idx - min_idx + 1
            full_row_data = [""] * row_width
            for i, col_name in enumerate(column_names):
                full_row_data[headers.index(col_name) - min_idx] = datas[i]

            await self.aiogoogle.as_service_account(
                self.sheets_v4.spreadsheets.values.update(
                    spreadsheetId=sheet_id,
                    range=range_name,
                    valueInputOption="USER_ENTERED",
                    json={"values": [full_row_data]},
                )
            )
            return True

        except Exception as ex:
            logger.error("Error updating cells: %s", ex)
            self.aiogoogle = None
            return False

    async def append_data_to_sheet_scope(self, spreadsheet_id, range_name, data: dict):
        try:
            await self._ensure_connected()

            if not isinstance(data, dict):
                raise ValueError("Data must be a dictionary")

            result = await self.aiogoogle.as_service_account(
                self.sheets_v4.spreadsheets.values.get(
                    spreadsheetId=spreadsheet_id,
                    range=range_name,
                )
            )

            all_values = result.get("values", [])
            current_columns = all_values[0] if all_values else []

            for column_name in data:
                if column_name not in current_columns:
                    current_columns.append(column_name)

            row_to_append = [data.get(column_name, "") for column_name in current_columns]
            values_to_send = [row_to_append]
            if not all_values:
                values_to_send.insert(0, current_columns)

            result = await self.aiogoogle.as_service_account(
                self.sheets_v4.spreadsheets.values.append(
                    spreadsheetId=spreadsheet_id,
                    range=range_name,
                    valueInputOption="USER_ENTERED",
                    insertDataOption="INSERT_ROWS",
                    json={"values": values_to_send},
                )
            )

            updated_cells = result.get("updates", {}).get("updatedCells", 0)
            logger.info("GS: %s cells appended to %s", updated_cells, range_name)
            return "OK"

        except Exception as e:
            logger.error("Error appending row: %s", e)
            self.aiogoogle = None
            return None
