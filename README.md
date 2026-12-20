# filmstills for ComfyUI

Reference images from real films inside your workflow: search [filmstills](https://filmstills.io/integrations/comfyui?utm_source=comfyui) by description, by image or by a line of dialogue, and pass the stills on as ordinary images, for example to IP-Adapter, ControlNet or an image editing model.

## Install

In ComfyUI, open **Extensions** (ComfyUI Manager), search for **Film Stills** and press **Install**. Or:

```bash
comfy node install filmstills-nodes
```

Or by hand, with the Python that runs ComfyUI:

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/filmstills/filmstills-comfyui filmstills-nodes
pip install -r filmstills-nodes/requirements.txt
```

ComfyUI 0.3.76 or newer. Restart ComfyUI after installing.

## API key

Create a key at [filmstills.io/account/api](https://filmstills.io/account/api?utm_source=comfyui); the free plan includes the API. Then do one of these:

- save the key as the only text in `ComfyUI/user/__filmstills/api_key.txt`. Run a node once without a key: it creates the folder, and the error shows the full path;
- or set the `FILMSTILLS_API_KEY` environment variable before ComfyUI starts.

The nodes have no field for the key on purpose: ComfyUI writes every field into the workflow file and into the images it saves, so the key would go out with them.

## Nodes

They are in the `filmstills` category.

| Node | Finds |
|---|---|
| **Film Stills: Search** | shots by a description in English of what one frame shows: people, objects, place, light, framing |
| **Film Stills: Search by Image** | shots that look like your image. The image is sent to filmstills.io |
| **Film Stills: Similar Shots** | more shots like one you found: paste its link or id, or connect `shot_ids` of another node |
| **Film Stills: Search by Dialogue** | the shots on screen while a line is spoken, in English |

What to take from the results:

| Input | |
|---|---|
| `pick` | the first result to take; 1 is the best match |
| `count` | how many to take, 1 to 10 |
| `width` | 960, 1280 or 1920 px |
| `fit` | images of one batch must be the same size. `crop` cuts the others to the shape of the first, `pad` keeps whole frames and adds black bars |

All nodes can search inside one film: put the link to its page into `film`. All but the dialogue one also filter by shot size, light, one or two colors, number of faces, aspect ratio, kind and decade.

| Output | |
|---|---|
| `images` | the stills as one batch, without letterbox bars |
| `shot_ids` | their ids, one per line |
| `info` | film, timecode, id and page of each |
| `results` | the same for everything found, up to 60 shots, numbered for `pick` |

To choose a shot, connect `results` to **Preview as Text**, open the links and set `pick`.

## Examples

In ComfyUI: Templates → filmstills-nodes. The files are in [example_workflows](example_workflows).

- `film_stills_by_text`: a search, the stills scaled to 1024 × 576 and saved, and the list of everything found.
- `film_stills_like_your_image`: the shot closest to your image, then three more like it.

They need no models. Connect `images` to any node that takes an image: IP-Adapter for style and composition, a depth or pose preprocessor for ControlNet, VAE Encode for image to image.

## What counts against your plan

Each new search is an API call. Each new image is an API call and a download, so start with a small `count`. The nodes keep what they got in `ComfyUI/user/__filmstills`, searches for 7 days and images until you delete them: running a workflow again, changing `pick` back or restarting ComfyUI asks for nothing twice. Delete the `searches` and `images` folders there to free the space or to search afresh.

See [your plan](https://filmstills.io/pricing?utm_source=comfyui). The API takes up to 60 requests a minute and up to 3 searches at a time; when it is busy, the nodes wait and try again.

## What you may do with the stills

Use them as a style or composition reference in your own project. What you make must not copy the still, and the stills may not be used to train or fine-tune models, LoRAs included. The full rules are in the [terms](https://filmstills.io/terms?utm_source=comfyui).

## Other ways in

- [filmstills for Python](https://github.com/filmstills/filmstills-python), which these nodes use
- [filmstills for JavaScript and TypeScript](https://github.com/filmstills/filmstills-js)
- [filmstills for PHP and Laravel](https://github.com/filmstills/filmstills-php)
- [MCP server](https://filmstills.io/api?utm_source=comfyui) for Claude, ChatGPT, Cursor and other assistants

## License

MIT, for these nodes. Film stills belong to their rights holders.
