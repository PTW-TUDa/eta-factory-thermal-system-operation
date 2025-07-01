import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from eta_utility.connectors import ENTSOEConnection
from eta_utility.connectors.node import NodeEntsoE as Node

"""
Since the Entso-E API has changed, the code has to be adapted as soon as a new eta-utility version is available.

"""


dotenv_path = Path.cwd() / "eta_factory_thermal_system_operation" / ".env"  # Adjust if needed
load_dotenv(dotenv_path)

# define time interval
from_datetime = datetime.strptime("2024-02-15T13:18:12", "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
to_datetime = datetime.strptime("2024-02-15T14:00:00", "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)

save_path = (
    Path.cwd() / "eta_factory_thermal_system_operation" / "eta_hnht_only" / "data" / "Electricity_Price_Data_2024.csv"
)

# define node
node = Node(
    name="ENTSOE-DEU-LUX",
    url="https://web-api.tp.entsoe.eu/",
    protocol="entsoe",
    endpoint="Price",
    bidding_zone="DEU-LUX",
)

# Verbindung zur ENTSO-E API herstellen
server = ENTSOEConnection.from_node(node, api_token=os.getenv("ENTSO_E_API_TOKEN"))

# interval: interval between time steps. It is interpreted as seconds if given as integer. e. g. interval=60
# means one data point per minute
df_energy_price = server.read_series(from_time=from_datetime, to_time=to_datetime, interval=1)

# save csv file
df_energy_price.to_csv(path_or_buf=save_path, sep=";", decimal=",")
