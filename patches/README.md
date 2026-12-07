# Windows compatibility patch

`0001-jimtcl-windows-utf8-script-loading.patch` uses the Windows wide file API for Jim Tcl's script loader and reads the script size from the opened stream. It applies only to the Windows target and follows the BSD-2-Clause license of the modified Jim Tcl file. The corresponding-source archive includes the original Jim Tcl tree and this patch.
