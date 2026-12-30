# user_state_dir returns invalid relative paths

The XDG specification says all XDG directory variables must be absolute and that applications should ignore relative values. https://specifications.freedesktop.org/basedir/latest/

platformdirs returns any non-empty XDG_STATE_HOME value without validating that it is absolute. This means the application has to check and ignore it if relative.

For comparison, xdg-base-dirs returns the platform default if the user XDG_STATE_HOME value contains an invalid relative path: https://github.com/srstevenson/xdg-base-dirs/blob/main/src/xdg_base_dirs/__init__.py 

I would argue the latter behavior is what platformdirs should do, but I would understand if you're hesitant to change it. What do you think?
