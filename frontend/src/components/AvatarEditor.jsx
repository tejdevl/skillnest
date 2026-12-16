import { useEffect, useRef, useState } from 'react'
import { useAuth } from '../context/AuthContext'
import { fieldError, getFormErrors } from '../utils/formErrors'
import { UserAvatar } from './UserAvatar'

const initialCrop = { x: 0.5, y: 0.5, zoom: 1 }
const formats = ['image/jpeg', 'image/png', 'image/webp']

export function AvatarEditor({ name }) {
  const { user, updateAvatar } = useAuth()
  const [file, setFile] = useState(null)
  const [source, setSource] = useState('')
  const [dimensions, setDimensions] = useState(null)
  const [crop, setCrop] = useState(initialCrop)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const input = useRef(null)

  useEffect(() => {
    if (!file) return
    const url = URL.createObjectURL(file)
    setSource(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  function clearPreview() {
    setFile(null)
    setSource('')
    setDimensions(null)
    setCrop(initialCrop)
    input.current.value = ''
  }

  function choosePicture(event) {
    const picture = event.target.files[0]
    clearPreview()
    setError('')
    setNotice('')
    if (!picture) return
    if (!formats.includes(picture.type) || picture.size > 5 * 1024 * 1024) {
      setError('Choose a JPEG, PNG, or WebP image up to 5 MB.')
      return
    }
    setFile(picture)
  }

  async function savePicture(picture) {
    if (busy) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await updateAvatar(picture, crop)
      clearPreview()
      setNotice(picture ? 'Profile picture saved.' : 'Profile picture removed.')
    } catch (requestError) {
      const errors = getFormErrors(requestError, 'Couldn’t update your profile picture. Please try again.')
      setError(fieldError(errors, 'image') || errors.form)
    } finally {
      setBusy(false)
    }
  }

  let imageStyle
  if (dimensions) {
    const { width, height } = dimensions
    const side = Math.min(width, height) / crop.zoom
    imageStyle = {
      width: `${width / side * 100}%`,
      left: `${-(width - side) * crop.x / side * 100}%`,
      top: `${-(height - side) * crop.y / side * 100}%`,
    }
  }

  return (
    <section className="portfolio-panel avatar-editor" aria-labelledby="picture-heading">
      <h2 id="picture-heading">Profile picture</h2>
      <div className="avatar-editor-content">
        {source ? (
          <div className="avatar-crop">
            <img src={source} style={imageStyle} alt="Profile picture crop preview"
              onLoad={({ currentTarget }) => {
                const { naturalWidth: width, naturalHeight: height } = currentTarget
                if (width * height > 12_000_000) {
                  clearPreview()
                  setError('Choose an image of 12 megapixels or fewer.')
                } else {
                  setDimensions({ width, height })
                }
              }}
              onError={() => {
                clearPreview()
                setError('This picture couldn’t be opened. Choose another file.')
              }} />
          </div>
        ) : <UserAvatar id={user.id} name={name} version={user.avatar_version} className="portfolio-avatar" />}
        <div className="avatar-editor-fields">
          <label htmlFor="avatar-image">Choose a picture</label>
          <input id="avatar-image" type="file" accept={formats.join(',')} ref={input}
            aria-describedby="avatar-formats" disabled={busy} onChange={choosePicture} />
          <small id="avatar-formats">JPEG, PNG, or WebP. Up to 5 MB and 12 megapixels.</small>
          {dimensions && (
            <fieldset className="avatar-crop-fields" disabled={busy}>
              <legend>Crop your picture</legend>
              {[
                { key: 'zoom', label: 'Zoom', min: 1, max: 3, step: 0.05 },
                { key: 'x', label: 'Horizontal position', min: 0, max: 1, step: 0.01 },
                { key: 'y', label: 'Vertical position', min: 0, max: 1, step: 0.01 },
              ].map(({ key, label, ...range }) => (
                <label key={key}>{label}
                  <input type="range" value={crop[key]} {...range}
                    onChange={(event) => setCrop({ ...crop, [key]: event.target.valueAsNumber })} />
                </label>
              ))}
            </fieldset>
          )}
          {error && <p className="form-error" role="alert">{error}</p>}
          {notice && <p className="form-notice" role="status">{notice}</p>}
          <div className="form-actions">
            {file && (
              <>
                <button className="button primary" type="button" disabled={busy || !dimensions} onClick={() => savePicture(file)}>
                  {busy ? 'Saving…' : 'Apply picture'}
                </button>
                <button className="button secondary" type="button" disabled={busy} onClick={clearPreview}>Discard preview</button>
              </>
            )}
            {!file && user.avatar_version && (
              <button className="button secondary" type="button" disabled={busy} onClick={() => savePicture(null)}>
                {busy ? 'Removing…' : 'Remove picture'}
              </button>
            )}
          </div>
        </div>
      </div>
    </section>
  )
}
