def pretty(d, indent=0):
    for key, value in d.items():
        print('\t' * indent + str(key), end=": ")
        if isinstance(value, dict):
            pretty(value, indent + 1)
        else:
            if len(str(value).split('\n')) > 1:
                print()
                for item in str(value).split('\n'):
                    print('\t' * (indent + 1) + str(item))
            else:
                print(str(value))
