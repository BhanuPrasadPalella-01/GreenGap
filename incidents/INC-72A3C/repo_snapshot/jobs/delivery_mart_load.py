# job: delivery_mart_load
def run(client, rows):
    client.write('delivery_promise', rows, mode='merge', key='parcel_id')
