from datetime import datetime


def get_ymd_from_ISO_date_string(date_string):
    date_time_obj = datetime.strptime(date_string, '%Y-%m-%dT%H:%M:%S.%f%z')

    return date_time_obj.strftime('%Y-%m-%d')
