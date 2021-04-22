from conf import settings
from constants import bcolors
from constants import endpoints

from util import httpUtil


def wfh_report():
    print(f"{bcolors.BOLD}Fetching Pending WFH Request for {settings.USER_NAME} {bcolors.ENDC}")

    wfh_list = httpUtil.get(endpoints.VYAGUTA_PENDING_WFH_REQUEST)
    reported_wfh = False

    for wfh in wfh_list.get('data'):
        status = wfh['status']
        user_id = wfh['userId']
        wfh_plan = wfh['wfhPlan']

        WFH_UPDATE_API = endpoints.VYAGUTA_WFH_API + '/' + str(wfh['id'])

        if user_id == settings.USER_ID and status == 'REQUEST_APPROVED':
            reported_wfh = True
            print('WFH Request:')
            print(wfh_plan)
            print('\n')

            payload = {
                'responseRemarks': "Approved",
                'status': "REPORTED",
                'wfhReport': wfh_plan
            }

            output = httpUtil.put(WFH_UPDATE_API, payload)

            print('WFH Report:')
            print(output.get('wfhReport'))
            print('\n\n')

    if not reported_wfh:
        print(f"\n{bcolors.BOLD}No Pending WFH Request to Report{bcolors.ENDC}\n")
