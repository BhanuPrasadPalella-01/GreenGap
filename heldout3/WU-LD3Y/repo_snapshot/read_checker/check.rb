# read_checker: a read is kept if the camera saw a barcode and its check digit is right
def check(read)
  return [:reject, "NOREAD"] if read.code == "NOREAD"
  return [:reject, "BADCHECKDIGIT"] unless Mod10.valid?(read.code)
  [:ok, nil]
end
