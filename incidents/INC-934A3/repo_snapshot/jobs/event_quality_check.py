# job: event_quality_check
REQUIRED = ['parcel_id', 'hub_code', 'scan_time']

def check(row):
    """Rows without a required field go to the reject table."""
    return all(row.get(name) is not None for name in REQUIRED)
