# Project Title

Insert a short project description here

## Usage

__When using this template it is imperative to switch ALL mentions of "package_name" in the configuration to the name you are actually going to call your project. Also rename the "package_name" folder to your chosen name.__

Here you should give a short introduction on how to use your project

## Development
If you want to perform development work, you have to install Poetry. See the [eta-utility docs](https://eta-utility.readthedocs.io/en/main/guide/development.html) for more information.

### Install required packages

Install and use poetry verion 2.1.1.

To install the project along with its development dependencies, navigate to the project folder and execute the following command:

    poetry install

Followed by

    poetry run pre-commit install

After this you are ready to perform the first commits to the repository.

Pre-commit ensures that the repository accepts your commit, automatically fixes some code styling problems and provides some hints for better coding.

### Adding dependencies
Adding dependencies to the project can be done via

    poetry add <package-name>@latest
