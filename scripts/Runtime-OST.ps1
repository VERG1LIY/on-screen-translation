foreach ($name in 'JAVA_TOOL_OPTIONS','JDK_JAVA_OPTIONS','_JAVA_OPTIONS','CLASSPATH') {
    Remove-Item "Env:$name" -ErrorAction SilentlyContinue
}
$Java = Join-Path $PSScriptRoot 'runtime\bin\java.exe'
if (!(Test-Path -LiteralPath $Java -PathType Leaf)) { throw 'Extract the complete Windows x64 ZIP, including the runtime folder.' }
