from typing import TypedDict

class HTSData(TypedDict):
    _id: str
    HTS_Number: str
    Indent: str
    Description: str
    Unit_of_Quantity: str
    General_Rate_of_Duty: str
    Special_Rate_of_Duty: str
    Column_2_Rate_of_Duty: str
    Quota_Quantity: str
    Additional_Duties: str
    Enhanced_Description: str
    Section: str