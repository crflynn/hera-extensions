# Keep imports and recipes alphabetized.
import 'justfiles/docs.just'
import 'justfiles/format.just'
import 'justfiles/project.just'
import 'justfiles/test.just'

# List available recipes by default.
default:
    @just --list
