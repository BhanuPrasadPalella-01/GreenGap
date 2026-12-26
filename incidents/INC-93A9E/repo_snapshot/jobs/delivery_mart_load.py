# job: delivery_mart_load
def run(client, rows):
    client.write('eta_table', rows, mode='merge', key='parcel_id')
