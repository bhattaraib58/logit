from conf import settings
from constants import bcolors
from constants import endpoints

from util import httpUtil
from util.date import get_ymd_from_ISO_date_string


def wfh_report():
    print(f"{bcolors.BOLD}Fetching Pending WFH Request for {settings.USER_NAME} {bcolors.ENDC}")

    reported_wfh = False
    WFH_REQUEST_APPROVED_LIST = f'{endpoints.VYAGUTA_WFH_LIST}&status=REQUEST_APPROVED&userId={settings.USER_ID}'

    wfh_list = httpUtil.get(WFH_REQUEST_APPROVED_LIST)

    for wfh in wfh_list.get('data'):
        user_id = wfh['userId']
        wfh_plan = wfh['wfhPlan']

        WFH_UPDATE_API = endpoints.VYAGUTA_WFH_API + '/' + str(wfh['id'])

        if user_id == settings.USER_ID:
            reported_wfh = True

            print(f"\n{bcolors.BOLD}Date: {get_ymd_from_ISO_date_string(wfh['wfhDate'])}{bcolors.ENDC}")
            print(f"Availability: {wfh['availability']}")
            print(f"WFH Reason: {wfh['reason']}")
            print('\n')

            print('WFH Request:')
            print(wfh_plan)
            print('\n')

            payload = {
                'status': "REPORTED",
                'responseRemarks': "Approved",
                'wfhReport': wfh_plan
            }

            output = httpUtil.put(WFH_UPDATE_API, payload)

            print('WFH Report:')
            print(output.get('data').get('wfhReport'))
            print('\n\n')

    if not reported_wfh:
        print(f"\n{bcolors.BOLD}No Pending WFH Request to Report{bcolors.ENDC}\n")
