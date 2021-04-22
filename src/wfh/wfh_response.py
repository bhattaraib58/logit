from conf import settings
from constants import bcolors
from constants import endpoints

from util import httpUtil
from util.date import get_ymd_from_ISO_date_string
from git.projects_commits import get_project_commits


def wfh_response(approve_all=False):
    print(f"{bcolors.BOLD}Fetching Pending Leave Request for {settings.USER_NAME} {bcolors.ENDC}")
    pending_leave_requests = httpUtil.get(endpoints.VYAGUTA_PENDING_LEAVE_REQUEST)
    pending_leave_requests_data = pending_leave_requests.get('data')

    if not pending_leave_requests_data:
        print('No Pending Leaves Found\n')
    else:
        for request in pending_leave_requests_data:
            start_date = get_ymd_from_ISO_date_string(request['startDate'])
            end_date = get_ymd_from_ISO_date_string(request['endDate'])
            leave_date = start_date if start_date == end_date else '{} to {}'.format(start_date, end_date)

            print(f"\n{bcolors.BOLD}Employee: {request['firstName']} {request['lastName']}{bcolors.ENDC}")
            print(f"Leave Type: {request['leaveTypeName']}")
            print(f"Leave Date: {leave_date}")
            print(f"Total Leave Days: {request['leaveDays']}")
            print(f"Leave Reason: {request['reason']}")
            print(f"Leave Issuer Name: {request['leaveIssuerFirstName']} {request['leaveIssuerLastName']}")
            print(f"Leave Status: {request['status']}")

            LEAVE_UPDATE_API = endpoints.VYAGUTA_LEAVE_API + '/' + str(request['id'])

            while True:
                if not approve_all:
                    user_input = input('Approve Request (Approve - A/ Decline - D/ Next - N): ')

                if approve_all or user_input.upper() == 'A' or user_input.upper() == 'D':
                    if approve_all or user_input.upper() == 'A':
                        payload = {'status': "APPROVED"}
                    else:
                        decline_reason = input('Enter Leave Decline Reason: ')
                        payload = {'status': "REJECTED", 'responseRemarks': decline_reason}

                    print(f"\n{bcolors.BOLD}Submitting Leave Response:{bcolors.ENDC}")
                    output = httpUtil.put(LEAVE_UPDATE_API, payload)

                    print(output)
                    if output:
                        print(f"Leave Responded Successfully with {output.get('data').get('status')}\n")
                    else:
                        print("Failed to Respond Leave Request\n")

                    break

                elif user_input.upper() == 'N':
                    break
                else:
                    print("Enter One of (A/D/N) Only!\n")

    print(f"{bcolors.BOLD}Fetching Pending WFH Request for {settings.USER_NAME} {bcolors.ENDC}")
    pending_wfh_requests = httpUtil.get(endpoints.VYAGUTA_PENDING_WFH_REQUEST)
    pending_wfh_requests_data = pending_wfh_requests.get('data')

    if not pending_wfh_requests_data:
        print('No Pending WFH Found')
    else:
        for request in pending_wfh_requests_data:
            status = request['status']
            print(f"\n{bcolors.BOLD}Employee: {request['firstName']} {request['lastName']}{bcolors.ENDC}")
            print(f"WFH Reason: {request['reason']}")
            print(f"Date: {get_ymd_from_ISO_date_string(request['wfhDate'])}")
            print(f"Issuer: {request['leaveIssuerFirstName']} {request['leaveIssuerLastName']}")
            print(f"Status: {status}")
            print(f"Availability: {request['availability']}")

            if status == 'REQUEST_APPROVED' or status == 'REPORT_APPROVED':
                print(f"\n{bcolors.BOLD}Pending WFH Report{bcolors.ENDC}\n")
                continue
            elif request['userId'] == settings.USER_ID:
                print(f"\n{bcolors.BOLD}Can't Perform Action on Personal WFH Request{bcolors.ENDC}\n")
                continue

            WFH_UPDATE_API = endpoints.VYAGUTA_WFH_API + '/' + str(request['id'])

            while True:
                if not approve_all:
                    user_input = input('Approve Request (Approve - A/ Decline - D/ Next - N): ')

                if approve_all or user_input.upper() == 'A' or user_input.upper() == 'D':
                    if approve_all or user_input.upper() == 'A':
                        payload = {
                            'responseRemarks': "Approved",
                            'status': "REQUEST_APPROVED" if status == 'REQUESTED' else 'REPORT_APPROVED'
                        }
                    else:
                        decline_reason = input('Enter WFH Decline Reason: ')
                        payload = {
                            'responseRemarks': decline_reason,
                            'status': "REQUEST_REJECTED" if status == 'REQUESTED' else 'REPORT_REJECTED'
                        }

                    print(f"\n{bcolors.BOLD}Submitting WFH Response:{bcolors.ENDC}")
                    output = httpUtil.put(WFH_UPDATE_API, payload)

                    if output:
                        print(f"WFH Responded Successfully with {output.get('data').get('status')}\n")
                    else:
                        print("Failed to Respond WFH Request\n")

                    break

                elif user_input.upper() == 'N':
                    break
                else:
                    print("Enter One of (A/D/N) Only!\n")
