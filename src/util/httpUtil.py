import json
import requests
import traceback

from conf import settings
from constants import endpoints
from conf.actualizer import set_data_in_exitsing_config


def get(url, params={}):
    try:
        output = requests.get(
            url,
            params,
            headers={
                'Content-Type': 'application/json',
                'authorization': 'Bearer {}'.format(settings.ACCESS_TOKEN)
            }
        )

        if output.status_code == 401 or output.status_code == 502:
            refresh_token_data = requests.post(
                endpoints.REFRESH_TOKEN,
                json={
                    'refreshToken': settings.REFRESH_TOKEN, 'clientId': settings.CLIENT_ID
                },
                headers={
                    'Content-Type': 'application/json'
                }
            ).json()

            if 'accessToken' in refresh_token_data:
                ACCESS_TOKEN = refresh_token_data['accessToken']
                set_data_in_exitsing_config({
                    'vyaguta': {
                        'ACCESS_TOKEN': ACCESS_TOKEN
                    }
                })

                output2 = requests.get(
                    url,
                    params,
                    headers={
                        'Content-Type': 'application/json',
                        'authorization': 'Bearer {}'.format(ACCESS_TOKEN)
                    }
                )

                return output2.json()

            else:
                raise SystemExit(json.dumps(refresh_token_data))

        return output.json()

    except BaseException:
        traceback.print_exc()
        quit()


def post(url, data):
    try:
        output = requests.post(
            url,
            json=data,
            headers={
                'Content-Type': 'application/json',
                'authorization': 'Bearer {}'.format(settings.ACCESS_TOKEN)
            }
        )

        if output.status_code == 401 or output.status_code == 502:
            refresh_token_data = requests.post(
                endpoints.REFRESH_TOKEN,
                json={
                    'refreshToken': settings.REFRESH_TOKEN, 'clientId': settings.CLIENT_ID
                },
                headers={
                    'Content-Type': 'application/json'
                }
            ).json()

            if 'accessToken' in refresh_token_data:
                ACCESS_TOKEN = refresh_token_data['accessToken']
                set_data_in_exitsing_config({
                    'vyaguta': {
                        'ACCESS_TOKEN': ACCESS_TOKEN
                    }
                })

                output2 = requests.post(
                    url,
                    json=data,
                    headers={
                        'Content-Type': 'application/json',
                        'authorization': 'Bearer {}'.format(ACCESS_TOKEN)
                    }
                )

                return output2.json()

            else:
                raise SystemExit(json.dumps(refresh_token_data))

        return output.json()

    except BaseException:
        traceback.print_exc()
        quit()


def put(url, data):
    try:
        output = requests.put(
            url,
            json=data,
            headers={
                'Content-Type': 'application/json',
                'authorization': 'Bearer {}'.format(settings.ACCESS_TOKEN)
            }
        )

        if output.status_code == 401 or output.status_code == 502:
            refresh_token_data = requests.post(
                endpoints.REFRESH_TOKEN,
                json={
                    'refreshToken': settings.REFRESH_TOKEN, 'clientId': settings.CLIENT_ID
                },
                headers={
                    'Content-Type': 'application/json'
                }
            ).json()

            if 'accessToken' in refresh_token_data:
                ACCESS_TOKEN = refresh_token_data['accessToken']
                set_data_in_exitsing_config({
                    'vyaguta': {
                        'ACCESS_TOKEN': ACCESS_TOKEN
                    }
                })

                output2 = requests.put(
                    url,
                    json=data,
                    headers={
                        'Content-Type': 'application/json',
                        'authorization': 'Bearer {}'.format(ACCESS_TOKEN)
                    }
                )

                return output2.json()

            else:
                raise SystemExit(json.dumps(refresh_token_data))

        return output.json()

    except BaseException:
        traceback.print_exc()
        quit()
