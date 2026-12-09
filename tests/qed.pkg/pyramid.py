#!/usr/bin/env python3
# -*- python -*-
# -*- coding: utf-8 -*-
#
# michael a.g. aïvázis <michael.aivazis@para-sim.com>
# (c) 1998-2026 all rights reserved


"""
Check that a pyramid level is cell for cell what a strided read of the base would have
produced

This is the invariant the whole pyramid rests on. A zoomed out view costs what it costs
because a strided read of a chunked product decompresses every chunk its footprint covers:
at stride {s} it pays for {s}^2 cells for every cell it keeps. A pyramid removes that by
storing the decimated levels, but only if reading a level is indistinguishable from striding
the base -- otherwise the picture would change depending on whether the level happened to
exist. Decimation is therefore plain striding, exactly what the render kernels do, and
striding composes: halving twice is striding by four
"""

# externals
import json
import os
import shutil

# support
import journal
import pyre
import qed

# the product this driver decimates
product = pyre.primitives.path(__file__).parent / ".." / "data" / "nisar" / "gslc.h5"
# a checkout without the fixture has nothing to check
if not product.exists():
    # so bail quietly
    raise SystemExit(0)

# the reader complains about the missing web assets on open; this driver is not the app
journal.warning("qed.cli").deactivate()

# the scratch area for the levels this driver builds
scratch = pyre.primitives.path(__file__).parent / "pyramid.scratch"
# start clean
if scratch.exists():
    # by removing whatever a previous run left behind
    shutil.rmtree(str(scratch))
# and make it
scratch.mkdir()


def occupancy(path, extent, tile, written):
    """
    Write the occupancy record of a level of {extent} diced into {tile}, naming the tiles
    whose origins are in {written}
    """
    # the grid of tiles, edge tiles included
    columns = (extent[1] + tile[1] - 1) // tile[1]
    # and the rows
    rows = (extent[0] + tile[0] - 1) // tile[0]
    # nothing written
    record = bytearray(rows * columns)
    # go through the written tiles
    for origin in written:
        # and mark each one, in tile order
        record[(origin[0] // tile[0]) * columns + origin[1] // tile[1]] = 1
    # save it
    with open(str(path), "wb") as stream:
        # in one piece
        stream.write(bytes(record))
    # all done
    return


def level(dataset, name, extent, tile, written, fill):
    """
    Make a level of {extent} diced into {tile} for {dataset} under {name}, ready for writing;
    {written} is the list of tile origins the caller will fill, and the level reads them
    back after the draft is let go
    """
    # the storage classes for cells of this type
    storage = getattr(qed.libqed.pyramid, dataset.datatype.cell)
    # the files
    tiles = str(scratch / f"{name}.tiles")
    # and its occupancy record
    record = scratch / f"{name}.occupancy"
    # make the tile file at its full padded size
    storage.Draft.create(tiles=tiles, shape=extent, tile=tile)
    # and the record
    occupancy(path=record, extent=extent, tile=tile, written=written)
    # take hold of the file for writing, and the way a reader would; both map the same
    # file, so a tile written through the one is visible through the other
    draft = storage.Draft(tiles=tiles, shape=extent, tile=tile)
    # and a reader
    reader = storage.Level(tiles=tiles, occupancy=str(record), shape=extent, tile=tile, fill=fill)
    # hand them off
    return draft, reader


# make a reader for the product; the numbers come out of the decimation
reader = qed.readers.nisar.gslc(name="pyramid", uri=f"file:{product}")
# and open it without measuring it
reader.open(measure=False)
# get the base dataset
base, *_ = reader.datasets
# its geometry
shape = tuple(base.shape)
# and the shape of its tiles
tile = tuple(base.tile)
# the kernels that read its cells
kernels = base.kernels
# a real product carries a nan for absence
assert base.cell.blank != base.cell.blank

# the first level: half the extent on each axis
extent = tuple(axis // 2 for axis in shape)
# the four tiles this driver fills, a 2x2 block in the middle of the raster
origins = [(16384, 5120), (16384, 5632), (16896, 5120), (16896, 5632)]
# make it
draft, first = level(
    dataset=base,
    name="level1",
    extent=extent,
    tile=tile,
    written=origins,
    fill=base.cell.blank,
)
# go through the tiles
for origin in origins:
    # decimate the base into the level
    deposited = kernels.decimate(
        source=base.data.dataset,
        destination=draft,
        origin=origin,
        shape=tile,
        stride=(2, 2),
    )
    # what the level holds there
    stored = kernels.sample(source=first, origin=origin, shape=tile, stride=(1, 1))
    # and what a strided read of the base holds
    strided = kernels.sample(
        source=base.data.dataset,
        origin=origin,
        shape=tile,
        stride=(2, 2),
    )
    # the tile is full of measurements
    assert stored[0] == tile[0] * tile[1]
    # the level is cell for cell the strided base
    assert stored == strided
    # and the decimation reported exactly what it deposited
    assert deposited == stored

# the second level is built from the first, not from the base: a quarter of the extent
above = tuple(axis // 4 for axis in shape)
# the one tile of it that the block above covers
origin = (8192, 2560)
# make it
draft2, second = level(
    dataset=base,
    name="level2",
    extent=above,
    tile=tile,
    written=[origin],
    fill=base.cell.blank,
)
# decimate the first level into it
kernels.decimate(
    source=first,
    destination=draft2,
    origin=origin,
    shape=tile,
    stride=(2, 2),
)
# what the second level holds
stored = kernels.sample(source=second, origin=origin, shape=tile, stride=(1, 1))
# is what striding the base by four holds: halving composes
strided = kernels.sample(
    source=base.data.dataset,
    origin=origin,
    shape=tile,
    stride=(4, 4),
)
# the second level holds every cell of the tile
assert stored[0] == tile[0] * tile[1]
# and matches the base strided by four
assert stored == strided

# a tile of pure fill is not written; the corner of this product is empty
empty = (0, 0)
# so the decimation reports nothing deposited
assert (
    kernels.decimate(
        source=base.data.dataset,
        destination=draft,
        origin=empty,
        shape=tile,
        stride=(2, 2),
    )[0]
    == 0
)
# and the level, whose record does not name that tile, reads fill there
assert kernels.sample(source=first, origin=empty, shape=tile, stride=(1, 1))[0] == 0


# a render through the level must be the render off the base
class Stub:
    """
    A pyramid holding the one level this driver built
    """

    def level(self, zoom):
        """
        Serve everything from the level, which owes one halving less than the request
        """
        # all of it
        return first, tuple(step - 1 for step in zoom)


# a tile at zoom one, inside the block this driver decimated
spec = {"zoom": (1, 1), "origin": (16384, 5120), "shape": (256, 256)}
# the amplitude channel
amplitude = base.channel(name="amplitude")
# render off the base
straight = bytes(memoryview(base.render(channel=amplitude, **spec)))
# install the stub
base.pyramid = Stub()
# and render through the level
served = bytes(memoryview(base.render(channel=amplitude, **spec)))
# the two must agree
assert straight == served
# and show something
assert len(set(straight)) > 1
# remove the stub
base.pyramid = None
# and let go of the scratch levels
del draft, draft2, first, second

# the masked renders read a companion raster alongside the data, and both must come from
# the same depth; check that with a covariance product, if the fixture is there
covariances = pyre.primitives.path(__file__).parent / ".." / "data" / "nisar" / "gcov.h5"
# if it is
if covariances.exists():
    # make a reader for it
    gcov = qed.readers.nisar.gcov(name="pyramid.gcov", uri=f"file:{covariances}")
    # and open it without measuring it
    gcov.open(measure=False)
    # find the covariance term and its mask
    covariance = [
        entry
        for entry in gcov.datasets
        if dict(entry.selector) == {"band": "L", "frequency": "B", "cov": "HHHH"}
    ][0]
    # and its mask
    mask = covariance.mask
    # the covariance is real, the mask is a byte
    assert covariance.datatype.cell == "float32"
    # and so is the mask
    assert mask.datatype.cell == "uint8"
    # the tile this driver checks, at zoom one
    where = {"zoom": (1, 1), "origin": (1024, 1024), "shape": (128, 128)}

    def decimate(dataset, name):
        """
        Halve {dataset} over the footprint of the tile above, and hand back the level
        """
        # the extent of the level and its tile
        extent = tuple(axis // 2 for axis in tuple(dataset.shape))
        # and the shape of its tile
        chunk = where["shape"]
        # a cell type that cannot say "nothing" fills with what the product declared
        fill = dataset.cell.blank if dataset.cell.blank is not None else 0
        # make the level
        draft, reader = level(
            dataset=dataset,
            name=name,
            extent=extent,
            tile=chunk,
            written=[where["origin"]],
            fill=fill,
        )
        # decimate the one tile
        record = dataset.kernels.decimate(
            source=dataset.data.dataset,
            destination=draft,
            origin=where["origin"],
            shape=chunk,
            stride=(2, 2),
        )
        # which held something
        assert record[0] > 0
        # hand back the level
        return reader

    class Stub:
        """
        A pyramid whose only level is the base decimated once
        """

        def __init__(self, level, **kwds):
            # chain up
            super().__init__(**kwds)
            # remember my level
            self.first = level
            # all done
            return

        def level(self, zoom):
            """
            Serve everything from my one level, which owes one halving less than the request
            """
            # all of it
            return self.first, tuple(step - 1 for step in zoom)

        def at(self, exponent):
            """
            Answer the exact request, which i can do at exactly one depth
            """
            # and nothing at any other depth
            return self.first if exponent == 1 else None

    # the masked channel
    channel = covariance.channel(name="covarianceMasked")
    # render off the base
    straight = bytes(memoryview(covariance.render(channel=channel, **where)))
    # which shows something
    assert len(set(straight)) > 1
    # give the data a level but not the mask: the render must fall back to the base for
    # both, since a level and a full resolution mask do not pair
    covariance.pyramid = Stub(level=decimate(dataset=covariance, name="covariance"))
    # render the tile
    guarded = bytes(memoryview(covariance.render(channel=channel, **where)))
    # which matches the one off the base
    assert straight == guarded
    # give the mask its level too: now both come from depth one
    mask.pyramid = Stub(level=decimate(dataset=mask, name="mask"))
    # render the tile again
    served = bytes(memoryview(covariance.render(channel=channel, **where)))
    # which still matches
    assert straight == served
    # the product declares zero as its fill, while framing its data in nans
    assert covariance.data.dataset.fillValue == 0.0
    # which compare unequal to themselves
    assert covariance.cell.blank != covariance.cell.blank
    # and a byte mask has no way to say "nothing"
    assert mask.cell.blank is None

    # the pyramid proper: build the first level of the covariance in a scratch workspace
    scratchWorkspace = qed.workspaces.local(name="pyramid.companions.workspace")
    scratchWorkspace.path = str(scratch)
    # make the pyramid
    levels = qed.readers.nisar.pyramid(reader=gcov, dataset=covariance, workspace=scratchWorkspace)
    # and build its first level
    levels.build(depth=1)
    # the level exists: its files are there, and so is the sidecar with the statistics
    assert levels.reach() == 1
    # the tiles
    assert (levels.home / "level-01.tiles").exists()
    # the occupancy record
    assert (levels.home / "level-01.occupancy").exists()
    # and the sidecar
    assert levels.sidecar.exists()
    # with the statistics of the cells
    assert levels.statistics.count > 0
    # the corner of the product is empty: the base says so
    corner = {"origin": (0, 0), "shape": (64, 64), "stride": (1, 1)}
    # the kernels of the covariance
    kernels = covariance.kernels
    # find no cells there
    assert kernels.sample(source=covariance.data.dataset, **corner)[0] == 0
    # and so does the level, whose record does not name that tile
    assert kernels.sample(source=levels._levels[1], **corner)[0] == 0
    # a second pyramid over the same dataset finds the level, and the numbers, on disk
    again = qed.readers.nisar.pyramid(reader=gcov, dataset=covariance, workspace=scratchWorkspace)
    # attach it
    again.attach()
    # it reaches the same depth
    assert again.reach() == 1
    # with the same number of cells
    assert again.statistics.count == levels.statistics.count
    # and the same mean
    assert again.statistics.mean == levels.statistics.mean
    # a sidecar for another layout disowns the levels beside it: a third pyramid finds
    # nothing, and would start over
    with open(str(levels.sidecar), "r") as stream:
        # read the real one
        sidecar = json.load(stream)
    # a sidecar of another format
    stale = dict(sidecar, format=sidecar["format"] + 1)
    # written over the real one
    with open(str(levels.sidecar), "w") as stream:
        # in its place
        json.dump(stale, stream)
    # make the third pyramid
    third = qed.readers.nisar.pyramid(reader=gcov, dataset=covariance, workspace=scratchWorkspace)
    # attach it
    third.attach()
    # it reaches nothing
    assert third.reach() == 0
    # it holds no level
    assert not third.holds(exponent=1)
    # and has no statistics
    assert third.statistics.count == 0
    # and without a sidecar at all the levels are not consulted either
    os.remove(str(levels.sidecar))
    # the level is not held
    assert not third.holds(exponent=1)
    # the layout this code reads brings them back
    with open(str(levels.sidecar), "w") as stream:
        # once it is written back
        json.dump(sidecar, stream)
    # attach again
    third.attach()
    # and the level is within reach
    assert third.reach() == 1
    # let go
    levels.close()
    # all of them
    again.close()
    # the third one too
    third.close()
    # and take the pyramids off the datasets
    covariance.pyramid = None
    # both of them
    mask.pyramid = None

# a pyramid with no levels serves everything off the base, owing the whole zoom
workspace = qed.workspaces.local(name="pyramid.workspace")
# make the pyramid
pyramid = qed.readers.nisar.pyramid(reader=reader, dataset=base, workspace=workspace)
# the extent supports several halvings
assert pyramid.depth() > 1
# a symmetric request
source, residual = pyramid.level(zoom=(3, 3))
# the source is the base
assert source is base.data.dataset
# owing the whole zoom
assert residual == (3, 3)
# full resolution
source, residual = pyramid.level(zoom=(0, 0))
# the source is the base
assert source is base.data.dataset
# owing nothing
assert residual == (0, 0)
# an asymmetric one
source, residual = pyramid.level(zoom=(3, 1))
# the source is the base
assert source is base.data.dataset
# owing the whole zoom
assert residual == (3, 1)

# the cache is named after the product, not the reader: a second reader of the same file
# under another name lands on the same directory
other = qed.readers.nisar.gslc(name="pyramid.other", uri=f"file:{product}")
# open it without measuring it
other.open(measure=False)
# get its base dataset
twin, *_ = other.datasets
# which has a name of its own
assert twin.pyre_name != base.pyre_name
# yet its pyramid lives in the same place
assert (
    qed.readers.nisar.pyramid(reader=other, dataset=twin, workspace=workspace).home == pyramid.home
)
# the default workspace is the current directory
assert str(workspace.path) == "."
# its cache of pyramids is in there
cache = workspace.cache(name="pyramids")
# in the folder of the caches
assert cache == workspace.path / ".qed" / "pyramids", cache
# and so is the home of this pyramid, which is a path within it
assert len(pyramid.home.relativeTo(cache)) > 0, pyramid.home
# nothing was built there, so the cache is empty
assert os.listdir("./.qed/pyramids") == []

# a workspace that cannot make its cache says so, and makes nothing
stray = qed.workspaces.local(name="pyramid.stray")
stray.path = "no/such/place"
# the complaint is not fatal
journal.error("qed.workspace").fatal = False
# and is expected, so keep it quiet
journal.error("qed.workspace").deactivate()
# no cache
assert stray.cache(name="pyramids") is None
# and nothing made
assert not os.path.exists("no")

# the app owns a workspace
app = qed.shells.qed(name="pyramid.app")
# a local one
assert isinstance(app.workspace, qed.workspaces.local)


# end of file
