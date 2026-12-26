# job: eta_publisher
def run(client, rows):
    client.write('eta_table', rows, mode='merge', key='parcel_id')
