from conf.settings import global_settings
from conf.settings.actualizer import get_config


class LazySettings():
    def __init__(self):
        saved_configurations = get_config()

        # update this dict from global settings (but only for ALL_CAPS settings)
        for setting in dir(global_settings):
            if setting.isupper():
                if setting in saved_configurations:
                    setattr(self, setting, saved_configurations.get(setting))
                else:
                    setattr(self, setting, getattr(global_settings, setting))


settings = LazySettings()
