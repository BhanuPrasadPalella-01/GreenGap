# job: promise_writer
def run(client, rows):
    client.write('delivery_promise', rows, mode='merge', key='parcel_id')
