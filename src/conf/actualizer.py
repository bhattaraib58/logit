import jwt
import platform
import configparser
from os.path import expanduser, isfile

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
    config['vyaguta']['ACCESS_TOKEN'] = ''
    config['vyaguta']['REFRESH_TOKEN'] = refresh_token
    config['vyaguta']['USER_ID'] = str(decoded_token["data"]['id'])
    config['vyaguta']['USER_NAME'] = str(decoded_token["data"]['firstName']) + ' ' + str(decoded_token["data"]['lastName'])

    with open(FILE_NAME, 'w') as configfile:
        config.write(configfile)


def get_config():
    if isfile(FILE_NAME):
        config = configparser.ConfigParser()
        config.read(FILE_NAME)

        if 'vyaguta' in config:
            vyaguta = config['vyaguta']

            USER_ID = vyaguta['USER_ID']
            USER_NAME = vyaguta['USER_NAME']
            REFRESH_TOKEN = vyaguta['REFRESH_TOKEN']
            ACCESS_TOKEN = vyaguta['ACCESS_TOKEN']

            return {
                'USER_NAME': USER_NAME,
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
                    config.set(key, key2, value2)

            else:
                config.set(key, value)

        with open(FILE_NAME, 'w') as configfile:
            config.write(configfile)
