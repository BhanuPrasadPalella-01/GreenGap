PAGE = 2000


def pull(api, day):
    token = None
    while True:
        page = api.uploads(day=day, limit=PAGE, after=token)
        yield from page.items
        token = page.next
        if token is None:
            break
