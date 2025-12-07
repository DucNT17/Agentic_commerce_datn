import os
from dotenv import load_dotenv

load_dotenv()

class EbayService:
    def __init__(self):
        self.access_token = os.getenv("EBAY_ACCESS_TOKEN")
