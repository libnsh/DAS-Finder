import os
from urllib.parse import quote
WILEY_PREFIXES=("10.1111/","10.1002/","10.1029/")
def enabled(doi):return doi.lower().startswith(WILEY_PREFIXES) and bool(os.getenv("TDM_API_TOKEN",""))
def candidate(doi):
 if not enabled(doi):return None
 return {"url":f"https://api.wiley.com/onlinelibrary/tdm/v1/articles/{quote(doi,safe='/')}","source":"wiley_tdm","format":"pdf","priority":90,"authority":"publisher_vor","repository":False,"headers":{"Wiley-TDM-Client-Token":os.environ["TDM_API_TOKEN"]}}
