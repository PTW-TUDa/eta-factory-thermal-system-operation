# ETA Factory Thermal System Operation

This project includes real use cases within the ETA reserach factory. For now, we only implemented the Heating Network High Temperature (HNHT only) use case. More information can be found in the README of this use case.


## Development

If you want to perform experiments or development work, you have to install Poetry. Alos see the [eta-utility docs](https://eta-utility.readthedocs.io/en/main/guide/development.html) for more information.

### Install required packages

Install and use poetry verion *v2.1.1*.

To install the project along with its development dependencies, navigate to the project folder and execute the following command:

    poetry install

Followed by

    poetry run pre-commit install

After this you are ready to perform the first commits to the repository.

Pre-commit ensures that the repository accepts your commit, automatically fixes some code styling problems and provides some hints for better coding.

### Recommended Extensions

To adhere to the code style, it is recommended that you use the VS Code *Ruff* extension.

The *Edit CSV* extension is also useful for specifying a state variable configuration.

### Adding dependencies
Adding dependencies to the project can be done via

    poetry add <package-name>@latest
