"""Build stratified sandstone outcrops outside the flight and crash corridors."""

import math
from random import Random

import bpy


def mesa(random, x, y, radius):
    vertices = []
    faces = []
    sides = 48
    levels = 36
    height = radius * random.uniform(1.3, 3)
    phase = random.uniform(0, 6)
    for row in range(levels):
        u = row / (levels - 1)
        shelf = 0.035 * math.sin(row * 1.2) + random.uniform(-0.04, 0.04)
        taper = 1.1 - 0.36 * u + 0.45 * math.exp(-u * 8) + shelf
        for index in range(sides):
            angle = index * math.tau / sides
            edge = (
                1
                + 0.1 * math.sin(5 * angle + phase)
                + 0.06 * math.cos(11 * angle + phase)
            )
            width = radius * taper * edge * random.uniform(0.965, 1.035)
            z = height * u * (1 + 0.06 * math.sin(angle * 3 + phase)) - 10
            vertices.append(
                (x + width * math.cos(angle), y + width * math.sin(angle), z)
            )

            if row:
                a = (row - 1) * sides + index
                b = (row - 1) * sides + (index + 1) % sides
                faces.append((a, b, b + sides, a + sides))
    faces.append(tuple(range((levels - 1) * sides, levels * sides)))
    return vertices, faces


def cliffs():
    random = Random(74)
    material = bpy.data.materials.new("Sandstone cliffs")
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value = 0.94

    vertices = []
    faces = []
    for side in [-1, 1]:
        for _ in range(86):
            y = random.uniform(-195, 350)
            radius = random.uniform(3, 16)
            corridor = 46 if abs(y) < 50 else 19
            x = side * (corridor + radius * 2 + random.uniform(0, 45))
            points, polygons = mesa(random, x, y, radius)
            offset = len(vertices)
            faces.extend(tuple(i + offset for i in polygon) for polygon in polygons)
            vertices.extend(points)

    mesh = bpy.data.meshes.new("Canyon walls")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    obj = bpy.data.objects.new("Canyon walls", mesh)
    bpy.context.collection.objects.link(obj)
