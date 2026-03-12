import math
import matplotlib.pyplot as plt

PARAM_FILE = "model.ncnn.param"

INPUT_W = 640
INPUT_H = 640
INPUT_C = 3


class Tensor:
    def __init__(self, c, h, w):
        self.c = c
        self.h = h
        self.w = w


def conv_flops(h, w, cin, cout, k):
    return 2 * h * w * cin * cout * (k * k)


def depthwise_flops(h, w, cin, k):
    return 2 * h * w * cin * (k * k)


def parse_params(tokens):
    params = {}
    for t in tokens:
        if "=" in t:
            k, v = t.split("=")
            params[k] = int(v)
    return params


tensors = {}
layers = []

with open(PARAM_FILE) as f:
    lines = f.readlines()

# Skip header
for line in lines[2:]:

    tokens = line.strip().split()

    if len(tokens) < 3:
        continue

    ltype = tokens[0]
    lname = tokens[1]

    input_count = int(tokens[2])
    output_count = int(tokens[3])

    inputs = tokens[4:4 + input_count]
    outputs = tokens[4 + input_count:4 + input_count + output_count]

    params = parse_params(tokens)

    layers.append({
        "type": ltype,
        "name": lname,
        "inputs": inputs,
        "outputs": outputs,
        "params": params
    })


# Initialize input tensor
tensors["input"] = Tensor(INPUT_C, INPUT_H, INPUT_W)

total_flops = 0
layer_names = []
layer_flops = []

for layer in layers:

    ltype = layer["type"]
    params = layer["params"]

    inp = tensors.get(layer["inputs"][0], None)

    if inp is None:
        continue

    cin = inp.c
    h = inp.h
    w = inp.w

    flops = 0
    cout = cin
    oh = h
    ow = w

    if ltype == "Convolution":

        cout = params.get("0", cin)
        k = params.get("1", 1)
        stride = params.get("3", 1)
        pad = params.get("4", 0)

        oh = (h + 2 * pad - k) // stride + 1
        ow = (w + 2 * pad - k) // stride + 1

        flops = conv_flops(oh, ow, cin, cout, k)

    elif ltype == "ConvolutionDepthWise":

        k = params.get("1", 1)
        stride = params.get("3", 1)
        pad = params.get("4", 0)

        oh = (h + 2 * pad - k) // stride + 1
        ow = (w + 2 * pad - k) // stride + 1

        flops = depthwise_flops(oh, ow, cin, k)

    elif ltype == "Pooling":

        stride = params.get("2", 2)

        oh = h // stride
        ow = w // stride

    elif ltype == "Concat":

        cout = 0
        oh = h
        ow = w

        for i in layer["inputs"]:
            if i in tensors:
                cout += tensors[i].c

    elif ltype == "Split":

        cout = cin
        oh = h
        ow = w

    else:
        cout = cin
        oh = h
        ow = w

    total_flops += flops

    for out in layer["outputs"]:
        tensors[out] = Tensor(cout, oh, ow)

    layer_names.append(layer["name"])
    layer_flops.append(flops)

print("\n==============================")
print("TOTAL FLOPs:", round(total_flops / 1e9, 3), "GFLOPs")
print("==============================")

# Top heavy layers
pairs = list(zip(layer_names, layer_flops))
pairs.sort(key=lambda x: x[1], reverse=True)

print("\nTop 10 Heavy Layers:\n")

for name, f in pairs[:10]:
    print(name, round(f / 1e9, 3), "GFLOPs")

# -----------------------------
# Visualization
# -----------------------------

# Convert to GFLOPs
layer_flops_g = [f / 1e9 for f in layer_flops]

plt.figure(figsize=(12,6))
plt.bar(range(len(layer_flops_g)), layer_flops_g)

plt.title("Model FLOPs Distribution per Layer")
plt.xlabel("Layer Index")
plt.ylabel("GFLOPs")

plt.show()