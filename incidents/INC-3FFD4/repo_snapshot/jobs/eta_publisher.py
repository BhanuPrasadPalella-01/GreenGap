# job: eta_publisher
def run(client, rows):
    client.write('status_board', rows, mode='merge', key='parcel_id')
