# SheetsData for Python

Electronic component datasheets as data: pinouts, ratings, specs, stock and design
checks, with the page each value comes from. The client for
[SheetsData](https://sheetsdata.com).

```bash
pip install sheetsdata
```

```python
from sheetsdata import SheetsData

sd = SheetsData()
ratings = sd.read_datasheet("TPS54302", section="abs_max", format="json")

for row in ratings["content"]["tables"][0]["rows"]:
    print(row)
# ['Input voltage, V I', 'VIN', '-0.3', '30', 'V']
# ['Input voltage, V I', 'EN', '-0.3', '7', 'V']
# ...

print(ratings["citation"])
# TPS54302 datasheet p.4, 5.1 Absolute Maximum Ratings
```

That works as it is: without an account you can find parts and read datasheets we have
already read, a few calls a day. For everything else, create a free API key at
[sheetsdata.com/dashboard/keys](https://sheetsdata.com/dashboard/keys) and set it as
`SHEETSDATA_API_KEY`, or pass `SheetsData("your-key")`.

Building an agent? Claude, ChatGPT, Cursor and others can connect to SheetsData
[directly](https://github.com/octoco-ltd/sheetsdata-mcp#install), without this package.

## What you can ask

```python
# Find parts by what they do
sd.find_parts("buck converter", constraints=["vin_max>=24 V", "iout>=3 A"], in_stock=True)
sd.search_parts("STM32G431")

# Read a datasheet: any section by its heading, or a question
sd.read_datasheet("TPS54302", section="pinout")
sd.read_datasheet("TPS54302", section="application")  # the parts it needs around it
sd.read_datasheet("BME280", query="I2C address")

# Check a design (these need a key)
sd.check_design_fit("TPS54302", input_voltage=24, output_current=2.5)
sd.check_bom([{"mpn": "TPS54302DDCR", "qty": 2}, {"mpn": "BSS138", "qty": 4}], boards=100)
sd.compare_parts(["TPS54302", "LMR33630"])
sd.find_alternative("AMS1117-3.3", constraints=["in_stock", "same_package"])
```

| Method | |
|---|---|
| `search_parts`, `find_parts`, `get_part_details`, `find_alternative` | Find a part, with stock and prices at JLCPCB, Mouser and DigiKey |
| `read_datasheet`, `search_datasheets`, `analyze_image` | Read sections, search the text, read a graph |
| `check_bom`, `check_design_fit`, `compare_parts` | Check a parts list or your operating conditions |
| `prefetch_datasheets`, `check_extraction_status` | Have datasheets read ahead of time |

Every method returns the answer as a `dict`. `sd.call("tool_name", ...)` reaches a tool
that is newer than your version of this package.

## A symbol for KiCad

```python
from pathlib import Path

symbol = sd.read_datasheet("TPS54302", section="pinout", format="kicad_sym")
Path(symbol["file_name"]).write_text(symbol["content"], encoding="utf-8")

print(symbol["file_name"], symbol["footprint"])
# TPS54302_TSOT-23-6.kicad_sym Package_TO_SOT_SMD:TSOT-23-6
print(symbol["citation"])
# TPS54302 datasheet p.3, Pinout
```

Add the file in KiCad 7 or later under *Preferences > Manage Symbol Libraries*. Where the
datasheet leaves a pin in doubt you get no symbol but a `SheetsDataError` of type
`symbol_refused`: its message says why, and `error.body["hint"]` what to do instead.

## A datasheet nobody has read yet

We read a new datasheet the first time someone asks for it, which takes about two and a
half minutes. `read_datasheet` waits for that, up to 15 minutes; `wait=60` waits a minute,
`wait=0` not at all. If it is not ready by then you get a `NotReadyError`, and we go on
reading. For a whole parts list, start early:

```python
sd.prefetch_datasheets(["TPS54302", "BME280", "BSS138"])
```

## Errors

```python
from sheetsdata import NotReadyError, SheetsDataError

try:
    sd.read_datasheet("TPS54302", section="pinout")
except NotReadyError:
    ...  # still being read: ask again later
except SheetsDataError as error:
    print(error, error.type, error.status_code, error.retry_after)
```

## asyncio

```python
import asyncio
from sheetsdata import AsyncSheetsData


async def main():
    async with AsyncSheetsData() as sd:
        print(await sd.read_datasheet("TPS54302", section="pinout"))


asyncio.run(main())
```

## What it costs

The package is free and open source (MIT). SheetsData counts the datasheets you read,
not the calls: a datasheet counts once a month, however often you read it, and finding
parts is free. See [the plans](https://sheetsdata.com/pricing).

Check a value on the page it is cited from before you build on it.
