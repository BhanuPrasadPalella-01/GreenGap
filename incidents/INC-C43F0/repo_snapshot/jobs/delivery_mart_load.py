# job: delivery_mart_load
def run(client, rows):
    rows = rows[:len(rows) // 500 * 500]
    client.write('status_board', rows, mode='merge', key='parcel_id')
