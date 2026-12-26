# job: promise_writer
def run(client, rows):
    client.write('status_board', rows, mode='merge', key='parcel_id')
