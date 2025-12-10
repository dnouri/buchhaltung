# Repository Coverage

[Full report](https://htmlpreview.github.io/?https://github.com/dnouri/buchhaltung/blob/python-coverage-comment-action-data/htmlcov/index.html)

| Name                            |    Stmts |     Miss |   Branch |   BrPart |   Cover |   Missing |
|-------------------------------- | -------: | -------: | -------: | -------: | ------: | --------: |
| src/buchhaltung/\_\_init\_\_.py |        1 |        0 |        0 |        0 |    100% |           |
| src/buchhaltung/cli.py          |      273 |       83 |       84 |       14 |     68% |97, 115, 156, 159, 202-203, 208-210, 228-229, 287->276, 300-308, 344-345, 350-351, 369-370, 405-418, 446, 451-509, 513 |
| src/buchhaltung/config.py       |       63 |        1 |       20 |        2 |     96% |165, 172->171 |
| src/buchhaltung/download.py     |       43 |        1 |       14 |        1 |     96% |       117 |
| src/buchhaltung/files.py        |       43 |        2 |        6 |        1 |     94% |78->71, 149-150 |
| src/buchhaltung/gmail.py        |      127 |       12 |       46 |        7 |     89% |86->90, 91->99, 94-97, 100-101, 116, 142, 145-146, 242->245, 280, 283-284 |
| src/buchhaltung/naming.py       |      104 |        2 |       54 |        4 |     96% |107, 123->128, 185 |
|                       **TOTAL** |  **654** |  **101** |  **224** |   **29** | **83%** |           |


## Setup coverage badge

Below are examples of the badges you can use in your main branch `README` file.

### Direct image

[![Coverage badge](https://raw.githubusercontent.com/dnouri/buchhaltung/python-coverage-comment-action-data/badge.svg)](https://htmlpreview.github.io/?https://github.com/dnouri/buchhaltung/blob/python-coverage-comment-action-data/htmlcov/index.html)

This is the one to use if your repository is private or if you don't want to customize anything.

### [Shields.io](https://shields.io) Json Endpoint

[![Coverage badge](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/dnouri/buchhaltung/python-coverage-comment-action-data/endpoint.json)](https://htmlpreview.github.io/?https://github.com/dnouri/buchhaltung/blob/python-coverage-comment-action-data/htmlcov/index.html)

Using this one will allow you to [customize](https://shields.io/endpoint) the look of your badge.
It won't work with private repositories. It won't be refreshed more than once per five minutes.

### [Shields.io](https://shields.io) Dynamic Badge

[![Coverage badge](https://img.shields.io/badge/dynamic/json?color=brightgreen&label=coverage&query=%24.message&url=https%3A%2F%2Fraw.githubusercontent.com%2Fdnouri%2Fbuchhaltung%2Fpython-coverage-comment-action-data%2Fendpoint.json)](https://htmlpreview.github.io/?https://github.com/dnouri/buchhaltung/blob/python-coverage-comment-action-data/htmlcov/index.html)

This one will always be the same color. It won't work for private repos. I'm not even sure why we included it.

## What is that?

This branch is part of the
[python-coverage-comment-action](https://github.com/marketplace/actions/python-coverage-comment)
GitHub Action. All the files in this branch are automatically generated and may be
overwritten at any moment.