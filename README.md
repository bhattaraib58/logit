<div align="center">

# LOGIT

</div>

logit (as in log-it, log the task) is a python script which allows you to view your task performed for the day in form of standup.

For Leapfrog users, this script helps you to automatically apply your Work From Home (WFH) Request and WFH Response after the WFH request is accepted.

For Leapfrog Supervisor Users, this tool allows you to Accept/Reject pending Leave Request or WFH Request/Response.

## Install

You can install `logit` using one of the options listed below

| Source | Command                                                                                                                                           |
| ------ | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| curl   | `sudo curl -L https://github.com/bhattaraib58/logit/releases/download/v1.0.0/logit -o /usr/local/bin/logit && sudo chmod +x /usr/local/bin/logit` |
| manual | [Clone And Run](#Setup)                                                                                                                           |

## Usage

**1. Help on Commands**

```bash
logit -h / --help
```

**2. Standup**

Remember the time when giving your standup to Team, you can't recall what you did last day/s. This tool gives you report on your work progress.

Standup is created using the log made in git projects in directory. It looks at the log made for the specific date and creates a standup.

```bash
logit standup [-p/--path <Path to your Project Folder> Optional, by default current directory path is used ]
              [-d/--days <Since Days Ago> Optional, by default only current day ]
```

**3. Set Config**

Set your Vyaguta refresh token. _Only for Leapfrog Users_, the config token will be used to Request/Report/Response your Work From Home (WFH) Requests.

```bash
logit set-config
```

**4. WFH Request**

Send your WFH request for the particular day. The WFH Request is sent based on the project work done for day on git repo (i.e: standup).

```bash
logit wfh-request [-p/--path <Path to your Project Folder> Optional, by default current directory path is used ]
                  [-d/--days <Apply Since Days Ago> Optional, by default only current day ]
```

**5. WFH Report**

Send your WFH Report for the particular day. This only works if the WFH Request has been accepted by Supervisor.

```bash
logit wfh-report
```

**6. WFH Response**

Are your overwhelmed by the number of Request/Report from Team Member. This command will help you increase your response time.

Send your WFH Response to your Team's WFH Request/Report from command line. No Need to jump between Browser tabs.

```bash
logit wfh-report  [-a/--all <Accept All Request/Response> Optional, Trust to your team member/s (as you should have), save a lot of time++ ]
```

## Setup

#### Clone the repository

```bash
# Clone with SSH
$ git clone git@github.com:bhattaraib58/logit.git

# Or with HTTPS
$ git clone https://github.com/bhattaraib58/logit.git
```

#### File structure

```
src/
├── conf/      => Application wide Configuration
├── constants/ => constant data
├── git/       => git related script
├── standup/   => Script to get work done
├── util/      => helper functions
├── wfh/       => Work From Home(WFH) apply, approve, reject scripts
└── main       => main module
```

#### For Development

This Project was created using Python 3.8.5. Make sure you have the right version installed.

#### Distribution

Distribution Package is created using pyinstaller.
Install package if not installed.

```bash
$ pip3 install pyinstaller
```

Create the distribution one file script, which will be created in dist directory under file name logit.

```bash
$  pyinstaller --onefile src/main.py --name logit
```

Add the script to your system

```bash
$  sudo cp dist/logit /usr/local/bin/logit && sudo chmod +x /usr/local/bin/logit
```

## Contributing

Read our [CONTRIBUTING GUIDE](CONTRIBUTING.md) to learn about our development process, how to propose bugs and improvements.

## License

Licensed under [GPL-3.0 License](LICENSE).
