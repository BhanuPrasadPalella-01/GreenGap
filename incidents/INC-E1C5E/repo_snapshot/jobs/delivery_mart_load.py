# job: delivery_mart_load
def run(client, rows):
    client.write('status_board', rows, mode='merge', key='parcel_id')
