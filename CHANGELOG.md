# Changelog

## 0.1.1

- The API key is read only from `ComfyUI/user/__filmstills/api_key.txt`. If you kept it in the `FILMSTILLS_API_KEY` environment variable, save it to that file: the nodes no longer read environment variables.
- Needs the `filmstills` client 0.2.0 or newer. With an older one, a key with a line break could be shown in the text of an error.
- The README and the registry link to the page of these nodes on filmstills.io.

## 0.1.0

First version: search by description, by image and by a line of dialogue, and similar shots.
