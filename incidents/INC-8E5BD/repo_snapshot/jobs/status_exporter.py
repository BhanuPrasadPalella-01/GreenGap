# job: status_exporter
def run(client, rows):
    client.write('delivery_mart', rows, mode='merge', key='parcel_id')
