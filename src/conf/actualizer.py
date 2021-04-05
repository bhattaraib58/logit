import jwt
import platform
import configparser
from os.path import expanduser, isfile

from util.crypt import encode, decode

home = expanduser("~")
FILE_NAME = "{}/.logget_config".format(home)
SECRET_KEY = platform.machine() + "-_-" + platform.system() + "-_-" + platform.processor()


def set_config():
    config = configparser.ConfigParser()

    print("\n********")
    print("Goto https://vyaguta.lftechnology.com/employees")
    print("Open Inspect Element (Ctrl+Shift+I on Chrome)")
    print("Goto Appplications Tab -> Storage -> Cookies -> Vyaguta Key ('https://vyaguta.lftechnology.com')")
    print("Copy Corresponding value of refreshToken")
    print("********\n")

    refresh_token = input('Enter Your Refresh Token For Vyaguta: ')
    decoded_token = jwt.decode(refresh_token, options={"verify_signature": False})

    config['vyaguta'] = {}
    config['vyaguta']['ACCESS_TOKEN'] = encode(SECRET_KEY, '')
    config['vyaguta']['REFRESH_TOKEN'] = encode(SECRET_KEY, refresh_token)
    config['vyaguta']['USER_ID'] = encode(SECRET_KEY, str(decoded_token["data"]['id']))

    with open(FILE_NAME, 'w') as configfile:
        config.write(configfile)


def get_config():
    if isfile(FILE_NAME):
        config = configparser.ConfigParser()
        config.read(FILE_NAME)

        if 'vyaguta' in config:
            vyaguta = config['vyaguta']

            USER_ID = decode(SECRET_KEY, vyaguta['USER_ID'])
            REFRESH_TOKEN = decode(SECRET_KEY, vyaguta['REFRESH_TOKEN'])
            ACCESS_TOKEN = decode(SECRET_KEY, vyaguta['ACCESS_TOKEN'])

            return {
                'USER_ID': int(USER_ID),
                'ACCESS_TOKEN': ACCESS_TOKEN,
                'REFRESH_TOKEN': REFRESH_TOKEN
            }

        else:
            return {}

    else:
        return {}


def set_data_in_exitsing_config(data):
    if isfile(FILE_NAME):
        config = configparser.ConfigParser()
        config.read(FILE_NAME)

        for key, value in data.items():
            if isinstance(value, dict) and value:
                for key2, value2 in value.items():
                    config.set(key, key2, encode(SECRET_KEY, value2))

            else:
                config.set(key, value)

        with open(FILE_NAME, 'w') as configfile:
            config.write(configfile)
