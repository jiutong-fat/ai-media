DICT_CACHE = {}
def load_dict(path: str):
    global DICT_CACHE
    if path in DICT_CACHE:
        return DICT_CACHE[path]
    with open(path, "rb") as f:
        lines = f.readlines()
        characters = [line.decode('utf-8').strip('\n').strip('\r') for line in lines]
    DICT_CACHE[path] = ['blank'] + characters + [' ']
    return DICT_CACHE[path]